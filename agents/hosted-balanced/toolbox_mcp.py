"""
ToolboxMCPClient — thin async MCP client for the Foundry toolbox endpoint.

Implements the subset of the MCP JSON-RPC protocol needed for skill discovery
and on-demand loading:

  resources/list   →  list_skills()
  resources/read   →  load_skill(name)

The toolbox exposes each skill as a resource with URI  skill://<name>/SKILL.md
Skills are NOT exposed as MCP tools — they are resources that the agent SDK
(or this client) surfaces as the callable `load_skill` tool.

Usage
-----
    toolbox = ToolboxMCPClient(project_endpoint, toolbox_name, credential)
    await toolbox.connect()

    skills = await toolbox.list_skills()
    # [{"name": "support-governance", "description": "...", "uri": "..."}]

    # Pass toolbox.load_skill as a MAF tool:
    agent = Agent(client=..., tools=[toolbox.load_skill], ...)
"""

import asyncio

import httpx
from azure.core.credentials import TokenCredential


class ToolboxMCPClient:
    """Minimal async MCP client scoped to a single Foundry toolbox."""

    _AUDIENCE = "https://ai.azure.com/.default"

    def __init__(
        self,
        project_endpoint: str,
        toolbox_name: str,
        credential: TokenCredential,
    ) -> None:
        self._endpoint = project_endpoint.rstrip("/")
        self._toolbox_name = toolbox_name
        self._credential = credential
        self._mcp_url = (
            f"{self._endpoint}/toolboxes/{toolbox_name}/mcp?api-version=v1"
        )
        self._skills: list[dict] = []

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _bearer(self) -> str:
        token = self._credential.get_token(self._AUDIENCE)
        return token.token

    async def _post(self, method: str, params: dict | None = None) -> dict:
        payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": method,
            "params": params or {},
        }
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                self._mcp_url,
                json=payload,
                headers={
                    "Authorization": f"Bearer {self._bearer()}",
                    "Content-Type": "application/json",
                },
            )
            response.raise_for_status()
            data = response.json()

        if "error" in data:
            raise RuntimeError(
                f"Toolbox MCP error [{method}]: {data['error']}"
            )
        return data.get("result", {})

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    async def connect(self) -> None:
        """
        Initialise MCP session and pre-fetch the skill index so that
        list_skills() can return synchronously once called.
        """
        result = await self._post("resources/list")
        resources = result.get("resources", [])

        # Each skill resource has uri = "skill://<name>/SKILL.md"
        self._skills = []
        for r in resources:
            uri: str = r.get("uri", "")
            if not uri.startswith("skill://"):
                continue
            # Extract name from  skill://<name>/SKILL.md
            parts = uri[len("skill://"):].split("/")
            name = parts[0] if parts else uri
            self._skills.append(
                {
                    "name": name,
                    "description": r.get("description", ""),
                    "uri": uri,
                    "mime_type": r.get("mimeType", "text/markdown"),
                }
            )

    async def list_skills(self) -> list[dict]:
        """Return the cached skill index (populated by connect())."""
        return list(self._skills)

    async def load_skill(self, name: str) -> str:
        """
        Load the full body of a skill by name.

        This is exposed directly as a MAF tool so the model can call it:
            load_skill(name="support-governance")

        Returns the SKILL.md content as a string.
        """
        # Try exact URI from discovery cache first, then canonical fallback URI.
        candidate_uris: list[str] = []
        if name.startswith("skill://"):
            candidate_uris.append(name)
        else:
            for skill in self._skills:
                if skill.get("name") == name and skill.get("uri"):
                    candidate_uris.append(str(skill["uri"]))
            candidate_uris.append(f"skill://{name}/SKILL.md")

        # Deduplicate while preserving order.
        deduped_uris: list[str] = []
        seen: set[str] = set()
        for uri in candidate_uris:
            if uri not in seen:
                seen.add(uri)
                deduped_uris.append(uri)

        last_error: Exception | None = None
        for attempt in range(1, 7):
            for uri in deduped_uris:
                try:
                    result = await self._post("resources/read", {"uri": uri})
                    contents = result.get("contents", [])
                    if not contents:
                        continue
                    text = contents[0].get("text", "")
                    if text:
                        return text
                except Exception as exc:  # noqa: BLE001
                    last_error = exc

            if attempt < 6:
                await asyncio.sleep(min(20.0, 2.0 ** attempt))

        if last_error is not None:
            raise RuntimeError(
                f"Failed to load skill '{name}' from toolbox after retries."
            ) from last_error

        return f"(skill '{name}' returned no content)"
