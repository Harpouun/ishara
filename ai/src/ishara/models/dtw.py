"""Dynamic time warping nearest neighbour: the evaluation baseline the encoder must beat (ADR-011)."""

import torch

DTW_FRAMES = 32  # both sequences are resampled to this length before alignment
PAIRS_PER_CHUNK = 4000  # bounds GPU memory: chunk x frames x frames distances


def dtw_distance(q: torch.Tensor, r: torch.Tensor) -> torch.Tensor:
    """Batched DTW. q, r: (P, T, D) position features. Returns (P,) path cost normalised by path length."""
    cost = torch.cdist(q, r)
    p, n, m = cost.shape
    prev = torch.cumsum(cost[:, 0], 1)
    for i in range(1, n):
        cur = torch.empty_like(prev)
        cur[:, 0] = prev[:, 0] + cost[:, i, 0]
        for j in range(1, m):
            cur[:, j] = cost[:, i, j] + torch.minimum(torch.minimum(prev[:, j], prev[:, j - 1]), cur[:, j - 1])
        prev = cur
    return prev[:, -1] / (n + m)


def dtw_scores(queries: torch.Tensor, refs: torch.Tensor, device: str) -> torch.Tensor:
    """Negative DTW distance of every query to every reference: (Q, R), higher is closer."""
    qi = torch.arange(len(queries)).repeat_interleave(len(refs))
    ri = torch.arange(len(refs)).repeat(len(queries))
    out = [
        dtw_distance(
            queries[qi[c : c + PAIRS_PER_CHUNK]].to(device), refs[ri[c : c + PAIRS_PER_CHUNK]].to(device)
        ).cpu()
        for c in range(0, len(qi), PAIRS_PER_CHUNK)
    ]
    return -torch.cat(out).view(len(queries), len(refs))
