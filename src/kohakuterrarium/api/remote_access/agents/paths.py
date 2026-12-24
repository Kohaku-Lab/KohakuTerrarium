"""What of an open address belongs to agents; everything else is for paired devices.

Behind a login in front of the address only ``/agents/*`` and ``/.well-known/*`` have to
stay public. The pages a person sees lie outside of them.
"""

ISSUER = "/agents"
MCP_PATH = "/agents/mcp"
TOKEN_PATH = "/agents/token"
REGISTER_PATH = "/agents/register"
START_PAGE = "/allow-agent/start"
ALLOW_PAGE = "/allow-agent"
WAIT_STEP = "/allow-agent/wait"
SERVER_FACTS = "/.well-known/oauth-authorization-server"
RESOURCE_FACTS = "/.well-known/oauth-protected-resource"

# Set in the scope by the door only: the agent a request came from.
AGENT_SCOPE_KEY = "kohakuterrarium.agent"
