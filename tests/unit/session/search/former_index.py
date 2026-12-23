"""Write the tables of the former memory index into a session file."""

import numpy as np
from kohakuvault import KVault, TextVault, VectorKVault

from kohakuterrarium.session.vault.handles import dispose


def write_former_index(path, texts, *, vectors=None):
    """``texts`` maps agents to block texts; ``vectors`` maps a text to its vector."""
    fts = TextVault(str(path), table="memory_fts")
    state = KVault(str(path), table="memory_state")
    fts.enable_auto_pack()
    state.enable_auto_pack()
    handles = [fts, state]
    for agent, contents in texts.items():
        rows = [
            (text, {"agent": agent, "type": "user", "block_id": f"{agent}:{i}"})
            for i, text in enumerate(contents)
        ]
        fts.insert_many(rows)
        state[f"{agent}:indexed_events"] = len(contents)
        state[f"{agent}:cursor:keywords"] = {"count": len(contents)}
    if vectors is not None:
        size = len(next(iter(vectors.values())))
        vec = VectorKVault(str(path), table=f"memory_vec_{size}d", dimensions=size)
        vec.enable_auto_pack()
        handles.append(vec)
        for agent, contents in texts.items():
            for text in contents:
                if text in vectors:
                    vec.insert(
                        np.asarray(vectors[text], dtype=np.float32),
                        {"agent": agent, "content": text},
                    )
            state[f"{agent}:cursor:vectors:{size}"] = {"count": len(contents)}
        state["vec_dimensions"] = size
    for handle in handles:
        dispose(handle)
