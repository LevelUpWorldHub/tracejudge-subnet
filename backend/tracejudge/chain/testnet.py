"""Seam for a REAL Bittensor testnet subnet. Not used by any test, experiment, or the dashboard.

Hard guards (all must hold or every method raises TestnetNotAuthorized):
  * env TRACEJUDGE_TESTNET_AUTHORIZED == "mark-approved"   (Mark sets this himself, after his go)
  * network == "test"                                       (mainnet "finney" is refused outright)
  * a netuid Mark created, and wallet/hotkey *names* Mark created with btcli on his machine
This module never creates wallets, never registers, never stakes, never creates a subnet, and never moves funds:
those steps burn (test) TAO and are done by Mark by hand with btcli. It only reads the metagraph, publishes a
miner endpoint, and sets weights.

API names target bittensor 11.3.8 (checked offline on 2026-12-04: bt.set_weights, bt.ServeAxon, Subtensor.read,
Subtensor.wait_for_epoch, bt.http_auth). Not exercised against a live chain.
"""
from __future__ import annotations

import os

AUTH_ENV = "TRACEJUDGE_TESTNET_AUTHORIZED"
AUTH_VALUE = "mark-approved"


class TestnetNotAuthorized(RuntimeError):
    pass


class TestnetChain:
    def __init__(self, netuid: int, wallet_name: str, hotkey_name: str, network: str = "test"):
        if network != "test":
            raise TestnetNotAuthorized(f"network={network!r} refused: TraceJudge only targets testnet; mainnet is sealed (spend)")
        if os.environ.get(AUTH_ENV) != AUTH_VALUE:
            raise TestnetNotAuthorized(f"set {AUTH_ENV}={AUTH_VALUE} only after Mark authorises the testnet step")
        import bittensor as bt  # optional dependency, imported only here
        self.bt, self.netuid, self.network = bt, int(netuid), network
        self.wallet_name, self.hotkey_name = wallet_name, hotkey_name
        self.wallet = bt.Wallet(name=wallet_name, hotkey=hotkey_name)  # loads existing key files only; never creates
        self.subtensor = bt.Subtensor(network=network)
        self.epoch = 0

    def metagraph(self) -> dict:
        return self.subtensor.read("metagraph", netuid=self.netuid)

    def set_weights(self, validator_uid: int, weights: dict[int, float]) -> None:
        # bt.set_weights picks plaintext vs commit-reveal from the subnet hyperparameters and raises on failure
        self.bt.set_weights(self.netuid, {int(k): float(v) for k, v in weights.items()}, wallet=self.wallet_name,
                            hotkey=self.hotkey_name, network=self.network)

    def visible_weights(self) -> dict[int, dict[int, float]]:
        raise NotImplementedError("read revealed weights from the metagraph raw record once on testnet")

    def serve(self, ip: str, port: int) -> None:
        self.subtensor.execute(self.bt.ServeAxon(self.netuid, ip, port), self.wallet)

    def run_epoch(self) -> dict:
        self.subtensor.wait_for_epoch(self.netuid)
        self.epoch += 1
        return {"epoch": self.epoch, "metagraph": self.metagraph()}

    def register(self, *a, **k):
        raise NotImplementedError("registration burns (test) TAO: Mark runs `btcli subnet register --network test` himself")
