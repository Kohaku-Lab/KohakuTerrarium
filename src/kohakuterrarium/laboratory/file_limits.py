"""What both ends of the ``terrarium.files`` namespace agree on."""

FILES_NAMESPACE = "terrarium.files"

# The largest file one request carries; larger ones are sent in chunks.
MAX_ONESHOT_BYTES = 1 * 1024 * 1024

# Leaves room for base64 and the APP envelope below the transport's limit.
STREAM_CHUNK_BYTES = 256 * 1024
