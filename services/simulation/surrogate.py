"""Fit a PhysicsNeMo interpolator and test on held-out mesh nodes."""

import json
import sys
import torch
from physicsnemo.models.mlp import FullyConnected
from importlib.metadata import version


def fit(report, device="cpu"):
    if report["model"] != "fixed-ends-1" or len(report["rise_k"]) != 65:
        raise ValueError("Expected the 64-cell FEniCSx result")
    torch.set_num_threads(1)
    torch.manual_seed(23)
    y = torch.tensor(report["rise_k"], dtype=torch.float64, device=device).reshape(
        -1, 1
    )
    if not torch.isfinite(y).all() or y.max() <= 0 or y.min() < 0:
        raise ValueError("Invalid temperature profile")
    x = torch.linspace(-1, 1, len(y), dtype=y.dtype, device=device).reshape(-1, 1)
    scale = y[::2].max()
    net = FullyConnected(
        in_features=1, out_features=1, layer_size=24, num_layers=2, activation_fn="tanh"
    ).to(device=device, dtype=y.dtype)
    optimizer = torch.optim.LBFGS(
        net.parameters(),
        max_iter=300,
        line_search_fn="strong_wolfe",
        tolerance_change=1e-14,
    )

    def closure():
        optimizer.zero_grad()
        loss = (net(x[::2]) - y[::2] / scale).square().mean()
        loss.backward()
        return loss

    optimizer.step(closure)
    with torch.no_grad():
        pred = net(x) * scale
        error = (pred[1::2] - y[1::2]).abs()
        relative = float(error.max() / scale)
    if not relative <= 0.005:
        raise ArithmeticError("Held-out error exceeds 0.5% of peak")
    return dict(
        model=report["model"],
        stock=report["stock"],
        heat_w=report["heat_w"],
        physicsnemo=version("nvidia-physicsnemo"),
        torch=torch.__version__,
        device=device,
        train_nodes=33,
        test_nodes=32,
        max_error_k=float(error.max()),
        max_error_over_peak=relative,
        predicted_rise_k=pred.flatten().tolist(),
    )


if __name__ == "__main__":
    json.dump(
        fit(json.load(sys.stdin), sys.argv[1] if len(sys.argv) > 1 else "cpu"),
        sys.stdout,
        allow_nan=False,
    )
