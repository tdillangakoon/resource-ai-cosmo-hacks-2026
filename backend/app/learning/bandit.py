"""Linear Thompson Sampling: one Bayesian linear model per ranking preset (arm).
reward ~ x . theta_arm. We sample theta from its posterior and play the arm with the best sampled reward, so
uncertain arms still get tried. It only ever chooses WHICH preset to rank with; hard filters are untouched."""

import numpy as np


class LinTS:
    def __init__(self, arms: list[str], dim: int, v: float = 0.3, lam: float = 1.0, seed: int | None = None):
        self.arms, self.dim, self.v = list(arms), dim, v
        self.A_inv = {a: np.eye(dim) / lam for a in self.arms}  # inverse of (lam*I + sum x x^T)
        self.b = {a: np.zeros(dim) for a in self.arms}
        self.n = {a: 0 for a in self.arms}
        self.rng = np.random.default_rng(seed)

    def mean_theta(self, arm: str) -> np.ndarray:
        return self.A_inv[arm] @ self.b[arm]

    def expected_reward(self, arm: str, x: np.ndarray) -> float:
        return float(x @ self.mean_theta(arm))

    def _sample_scores(self, x: np.ndarray) -> dict[str, float]:
        scores = {}
        for a in self.arms:
            cov = (self.v**2) * self.A_inv[a]
            L = np.linalg.cholesky(cov + 1e-12 * np.eye(self.dim))
            theta = self.mean_theta(a) + L @ self.rng.standard_normal(self.dim)
            scores[a] = float(x @ theta)
        return scores

    def choose(self, x: np.ndarray) -> str:
        scores = self._sample_scores(x)
        return max(scores, key=scores.get)

    def propensities(self, x: np.ndarray, draws: int = 300) -> dict[str, float]:
        """Monte-Carlo estimate of P(arm | x), stored with each decision so it can be audited later."""
        counts = dict.fromkeys(self.arms, 0)
        for _ in range(draws):
            counts[self.choose(x)] += 1
        return {a: c / draws for a, c in counts.items()}

    def update(self, arm: str, x: np.ndarray, reward: float) -> None:
        Ax = self.A_inv[arm] @ x
        self.A_inv[arm] = self.A_inv[arm] - np.outer(Ax, Ax) / (1.0 + x @ Ax)  # Sherman-Morrison
        self.b[arm] = self.b[arm] + reward * x
        self.n[arm] += 1
