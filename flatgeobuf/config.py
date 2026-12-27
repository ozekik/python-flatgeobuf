from __future__ import annotations


class Config:
    global_instance: Config

    def __init__(
        self,
        *,
        max_batch_bytes: int = 4 * 1024 * 1024,
        max_batch_features: int = 1024,
        max_feature_bytes: int | None = None,
        extra_request_threshold: int = 256 * 1024,
    ):
        if min(max_batch_bytes, max_batch_features) < 1 or (
            max_feature_bytes is not None and max_feature_bytes < 1
        ):
            raise ValueError("Read limits must be positive")
        self.max_batch_bytes = max_batch_bytes
        self.max_batch_features = max_batch_features
        self.max_feature_bytes = max_feature_bytes
        self.set_extra_request_threshold(extra_request_threshold)

    def extra_request_threshold(self):
        return self._extra_request_threshold

    def set_extra_request_threshold(self, bytes):
        if bytes < 0:
            raise ValueError("extra_request_threshold cannot be negative")
        self._extra_request_threshold = bytes


Config.global_instance = Config()
