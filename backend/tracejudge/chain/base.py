from __future__ import annotations

from typing import Protocol


class ChainBackend(Protocol):
    """What validators/miners need from a chain. LocalChain and TestnetChain both implement this."""

    epoch: int

    def metagraph(self) -> dict: ...                                        # uids, hotkeys, roles, stake, incentive, dividends
    def set_weights(self, validator_uid: int, weights: dict[int, float]) -> None: ...
    def visible_weights(self) -> dict[int, dict[int, float]]: ...          # latest *revealed* weights per validator
    def run_epoch(self) -> dict: ...                                        # local: settle; testnet: wait for the chain's epoch
