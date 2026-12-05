import hashlib

import numpy as np


class MinimalGCN:
    def __init__(self, input_width, config, seed):
        self.config = config
        rng = np.random.Generator(np.random.PCG64(seed))
        hidden = config["hidden_width"]
        self.w1 = rng.normal(0, 1 / np.sqrt(input_width), size=(input_width, hidden))
        self.w2 = rng.normal(0, 1 / np.sqrt(hidden), size=(hidden, 1))

    def predict(self, sample):
        propagated = sample["adjacency"] @ sample["features"]
        hidden = np.maximum(propagated @ self.w1, 0)
        logits = (sample["adjacency"] @ hidden @ self.w2).ravel()
        return 1 / (1 + np.exp(-np.clip(logits, -30, 30)))

    def train_epoch(self, samples):
        grad_w1 = np.zeros_like(self.w1)
        grad_w2 = np.zeros_like(self.w2)
        losses = []
        for sample in samples:
            x, adjacency, labels = sample["features"], sample["adjacency"], sample["labels"]
            propagated = adjacency @ x
            pre_activation = propagated @ self.w1
            hidden = np.maximum(pre_activation, 0)
            aggregated_hidden = adjacency @ hidden
            logits = (aggregated_hidden @ self.w2).ravel()
            scores = 1 / (1 + np.exp(-np.clip(logits, -30, 30)))
            positive_weight = max((len(labels) - labels.sum()) / max(labels.sum(), 1), 1.0)
            weights = np.where(labels == 1, positive_weight, 1.0)
            clipped = np.clip(scores, 1e-15, 1 - 1e-15)
            losses.extend((-weights * (labels * np.log(clipped) + (1 - labels) * np.log(1 - clipped))).tolist())
            dlogits = weights * (scores - labels) / len(labels)
            grad_w2 += aggregated_hidden.T @ dlogits[:, None]
            dhidden = adjacency.T @ (dlogits[:, None] @ self.w2.T)
            grad_w1 += propagated.T @ (dhidden * (pre_activation > 0))
        scale = 1 / len(samples)
        self.w1 -= self.config["learning_rate"] * grad_w1 * scale
        self.w2 -= self.config["learning_rate"] * grad_w2 * scale
        if not np.isfinite(self.w1).all() or not np.isfinite(self.w2).all():
            raise ValueError("training produced non-finite parameters")
        loss = float(np.mean(losses))
        if not np.isfinite(loss):
            raise ValueError("training produced non-finite loss")
        return loss

    def state(self):
        return self.w1.copy(), self.w2.copy()

    def restore(self, state):
        self.w1, self.w2 = (state[0].copy(), state[1].copy())

    def semantic_hash(self):
        digest = hashlib.sha256()
        for name, value in (("w1", self.w1), ("w2", self.w2)):
            digest.update(name.encode("ascii"))
            digest.update(str(value.shape).encode("ascii"))
            digest.update(str(value.dtype).encode("ascii"))
            digest.update(value.astype("<f8", copy=False).tobytes(order="C"))
        return digest.hexdigest()
