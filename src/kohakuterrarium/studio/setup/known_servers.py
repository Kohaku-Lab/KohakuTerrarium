"""Model servers of one's own: where they listen by default and what starts them."""

# Whose port it is. Several share the others: 8000 vLLM and Rapid-MLX, 8080 MLX LM
# and older llama.cpp, 9931 llama.cpp.
PORTS = {11434: "ollama", 1234: "lmstudio", 8000: "", 8080: "", 9931: ""}

START = {"ollama": "ollama serve", "lmstudio": "lms server start"}

__all__ = ["PORTS", "START"]
