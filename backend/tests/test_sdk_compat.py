"""If the optional bittensor SDK is installed, check the names the testnet seam relies on exist (offline)."""
import pytest

bt = pytest.importorskip("bittensor")


def test_v11_names_used_by_testnet_seam():
    for n in ("set_weights", "ServeAxon", "Subtensor", "Wallet", "http_auth"):
        assert hasattr(bt, n), n
    for m in ("read", "execute", "wait_for_epoch"):
        assert hasattr(bt.Subtensor, m), m
    for f in ("sign", "verify", "configure_verifier"):
        assert hasattr(bt.http_auth, f), f
