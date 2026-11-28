"""Sign encoder: Linear -> depthwise Conv1D blocks -> Transformer -> attention pooling -> unit-length embedding.

Signs are recognised by cosine similarity to reference clips (prototypes), so new signs need no retraining.
"""

import torch
import torch.nn.functional as F
from torch import nn

from ishara.config import (
    COSFACE_MARGIN,
    COSFACE_SCALE,
    EMBEDDING_DIM,
    ENCODER_CONV_BLOCKS,
    ENCODER_CONV_KERNEL,
    ENCODER_DROPOUT,
    ENCODER_HEADS,
    ENCODER_TRANSFORMER_LAYERS,
    ENCODER_WIDTH,
    WINDOW_FRAMES,
)

_MASK_FILL = -1e4


class ConvBlock(nn.Module):
    def __init__(self, d: int, kernel: int, dropout: float):
        super().__init__()
        self.norm = nn.LayerNorm(d)
        self.dw = nn.Conv1d(d, d, kernel, padding=kernel // 2, groups=d)
        self.ff = nn.Sequential(nn.Linear(d, 2 * d), nn.GELU(), nn.Dropout(dropout), nn.Linear(2 * d, d))

    def forward(self, x: torch.Tensor, mask: torch.Tensor) -> torch.Tensor:
        h = self.norm(x).masked_fill(~mask[..., None], 0)
        h = self.dw(h.transpose(1, 2)).transpose(1, 2)
        return x + self.ff(h)


class Encoder(nn.Module):
    def __init__(
        self,
        in_dim: int,
        d: int = ENCODER_WIDTH,
        emb: int = EMBEDDING_DIM,
        frames: int = WINDOW_FRAMES,
        dropout: float = ENCODER_DROPOUT,
    ):
        super().__init__()
        self.proj = nn.Sequential(nn.Linear(in_dim, d), nn.LayerNorm(d), nn.GELU(), nn.Dropout(dropout))
        self.convs = nn.ModuleList([ConvBlock(d, ENCODER_CONV_KERNEL, dropout) for _ in range(ENCODER_CONV_BLOCKS)])
        self.pos = nn.Parameter(torch.zeros(1, frames, d))
        layer = nn.TransformerEncoderLayer(
            d, ENCODER_HEADS, 2 * d, dropout, activation="gelu", batch_first=True, norm_first=True
        )
        self.tf = nn.TransformerEncoder(layer, ENCODER_TRANSFORMER_LAYERS, enable_nested_tensor=False)
        self.pool = nn.Linear(d, 1)
        self.head = nn.Sequential(nn.LayerNorm(d), nn.Linear(d, emb))

    def forward(self, x: torch.Tensor, mask: torch.Tensor) -> torch.Tensor:
        h = self.proj(x)
        for block in self.convs:
            h = block(h, mask)
        h = self.tf(h + self.pos[:, : h.shape[1]], src_key_padding_mask=~mask)
        w = self.pool(h).squeeze(-1).masked_fill(~mask, _MASK_FILL).softmax(-1)
        return F.normalize(self.head((w[..., None] * h).sum(1)), dim=-1)


class CosFace(nn.Module):
    """Cosine classifier with an additive margin; used only while training the encoder."""

    def __init__(self, emb: int, classes: int, scale: float = COSFACE_SCALE, margin: float = COSFACE_MARGIN):
        super().__init__()
        self.w = nn.Parameter(torch.randn(classes, emb) * 0.01)
        self.scale, self.margin = scale, margin

    def forward(self, z: torch.Tensor, y: torch.Tensor | None = None) -> torch.Tensor:
        cos = z @ F.normalize(self.w, dim=-1).T
        if y is not None:
            cos = cos - self.margin * F.one_hot(y, cos.shape[1])
        return self.scale * cos


class PrototypeRecogniser(nn.Module):
    """Encoder plus reference embeddings: scores = best cosine per vocabulary sign. This is what gets exported."""

    def __init__(self, encoder: Encoder, refs: torch.Tensor, owner: torch.Tensor, n_signs: int):
        super().__init__()
        self.encoder = encoder
        self.register_buffer("refs", refs)
        self.register_buffer("onehot", F.one_hot(owner, n_signs).float())

    def forward(self, x: torch.Tensor, mask: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        z = self.encoder(x, mask)
        sim = (z @ self.refs.T).unsqueeze(-1)
        # cosine is in [-1, 1]; pushing other signs' references 4 below keeps them out of each sign's max
        per_sign = sim * self.onehot - (1 - self.onehot) * 4.0
        return per_sign.max(dim=1).values, z
