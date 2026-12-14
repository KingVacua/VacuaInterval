// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

import {Test, Vm} from "forge-std/Test.sol";
import {IERC20} from "@openzeppelin/contracts/token/ERC20/IERC20.sol";
import {BridgeTypes} from "../src/libraries/BridgeTypes.sol";
import {BridgeBase} from "../src/common/BridgeBase.sol";
import {ValidatorSet} from "../src/validators/ValidatorSet.sol";
import {BridgeVault} from "../src/source/BridgeVault.sol";
import {BridgeMinter} from "../src/destination/BridgeMinter.sol";
import {WrappedToken} from "../src/destination/WrappedToken.sol";
import {MockToken} from "./mocks/Tokens.sol";

/// @dev Drives both legs through lock, mint, burn and unlock with valid signatures.
///      Calls are serialized: a lock is minted once, in order, and a burn is unlocked once.
contract BridgeHandler {
    Vm private constant VM = Vm(address(uint160(uint256(keccak256("hevm cheat code")))));

    uint256 private constant ETH = 1;
    uint256 private constant ARB = 42161;
    uint256 private constant MAX_AMOUNT = 10 ether;

    struct Lock {
        uint256 nonce;
        uint256 amount;
    }

    struct Burn {
        uint256 nonce;
        uint256 amount;
    }

    BridgeVault private immutable vault;
    BridgeMinter private immutable minter;
    WrappedToken private immutable wrapped;
    MockToken private immutable token;
    address private immutable bob;
    uint256[] private keys;

    Lock[] private _locks;
    Burn[] private _burns;
    uint256 private _minted;
    uint256 private _unlocked;

    constructor(BridgeVault vault_, BridgeMinter minter_, MockToken token_, address bob_, uint256[] memory keys_) {
        vault = vault_;
        minter = minter_;
        wrapped = minter_.wrapped();
        token = token_;
        bob = bob_;
        keys = keys_;
    }

    function lock(uint256 amount) external {
        amount = 1 + (amount % MAX_AMOUNT);
        token.mint(address(this), amount);
        token.approve(address(vault), amount);
        VM.chainId(ETH);
        uint256 got = vault.lock(bob, amount, ARB);
        _locks.push(Lock(vault.nextNonce() - 1, got));
    }

    function mint() external {
        if (_minted == _locks.length) return;
        Lock memory l = _locks[_minted];
        _minted += 1;
        BridgeTypes.Transfer memory t = BridgeTypes.Transfer(
            ETH, address(vault), ARB, address(minter), address(this), address(this), l.amount, l.nonce
        );
        VM.chainId(ARB);
        minter.mint(t, _sign(minter, t));
    }

    function burn(uint256 amount) external {
        uint256 bal = wrapped.balanceOf(address(this));
        if (bal == 0) return;
        amount = 1 + (amount % bal);
        VM.chainId(ARB);
        uint256 nonce = minter.nextNonce();
        minter.burn(bob, amount, ETH);
        _burns.push(Burn(nonce, amount));
    }

    function unlock() external {
        if (_unlocked == _burns.length) return;
        Burn memory b = _burns[_unlocked];
        _unlocked += 1;
        BridgeTypes.Transfer memory t = BridgeTypes.Transfer(
            ARB, address(minter), ETH, address(vault), address(this), address(this), b.amount, b.nonce
        );
        VM.chainId(ETH);
        vault.unlock(t, _sign(vault, t));
    }

    function _sign(BridgeBase leg, BridgeTypes.Transfer memory t) private view returns (bytes[] memory sigs) {
        bytes32 digest = leg.digestOf(t);
        sigs = new bytes[](2);
        for (uint256 i; i < 2; ++i) {
            (uint8 v, bytes32 r, bytes32 s) = VM.sign(keys[i], digest);
            sigs[i] = abi.encodePacked(r, s, v);
        }
    }
}

contract BridgeInvariantTest is Test {
    uint256 constant ETH = 1;
    uint256 constant ARB = 42161;
    uint256 constant CAP = 1_000_000 ether;
    uint256 constant WINDOW = 1 days;

    address admin = makeAddr("multisig");
    address pauser = makeAddr("guardian");
    address bob = makeAddr("bob");

    uint256[] pks;
    address[] vals;

    ValidatorSet ethSet;
    ValidatorSet arbSet;
    MockToken token;
    BridgeVault vault;
    BridgeMinter minter;
    WrappedToken wrapped;

    function setUp() public {
        // 3 validators, threshold 2; keep keys sorted by address.
        uint256[3] memory raw = [uint256(0xA11CE), 0xB0B, 0xC0FFEE];
        for (uint256 i; i < 3; ++i) {
            pks.push(raw[i]);
        }
        _sortKeys();
        for (uint256 i; i < 3; ++i) {
            vals.push(vm.addr(pks[i]));
        }

        vm.chainId(ETH);
        ethSet = new ValidatorSet(admin, vals, 2);
        token = new MockToken();
        vault = new BridgeVault(IERC20(address(token)), admin, 1 days, pauser, ethSet, ARB, CAP, WINDOW);

        vm.chainId(ARB);
        arbSet = new ValidatorSet(admin, vals, 2);
        minter = new BridgeMinter("Wrapped Mock", "wMOCK", 18, admin, 1 days, pauser, arbSet, ETH, CAP, WINDOW);
        wrapped = minter.wrapped();

        vm.prank(admin);
        minter.setRemoteBridge(address(vault));
        vm.chainId(ETH);
        vm.prank(admin);
        vault.setRemoteBridge(address(minter));

        targetContract(address(new BridgeHandler(vault, minter, token, bob, pks)));
    }

    function _sortKeys() internal {
        for (uint256 i; i < pks.length; ++i) {
            for (uint256 j = i + 1; j < pks.length; ++j) {
                if (vm.addr(pks[j]) < vm.addr(pks[i])) (pks[i], pks[j]) = (pks[j], pks[i]);
            }
        }
    }

    /// @notice Wrapped supply can never exceed the tokens the vault holds in escrow.
    function invariant_supplyNeverExceedsLocked() public view {
        assertLe(wrapped.totalSupply(), vault.totalLocked());
    }

    /// @notice Every locked token is still in the vault: accounting matches the balance.
    function invariant_lockedMatchesVaultBalance() public view {
        assertEq(token.balanceOf(address(vault)), vault.totalLocked());
    }
}
