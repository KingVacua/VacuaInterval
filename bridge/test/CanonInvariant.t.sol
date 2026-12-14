// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

import {Test} from "forge-std/Test.sol";
import {CanonBridge} from "../src/canon/CanonBridge.sol";
import {ValidatorSet} from "../src/validators/ValidatorSet.sol";

/// @notice Drives lock, promote, mint, burn, unlock and retire. Impossible calls return early,
///         so a clean campaign has zero reverts.
contract CanonHandler is Test {
    CanonBridge public immutable bridge;
    bytes32 public immutable project;
    address public immutable curator;
    address public immutable sovereign;

    uint256[] public keys;
    address[] public sessions;
    bytes32[] public artifacts;

    bytes32[] public grantIds;
    bytes32[] public grantArtifacts;
    address[] public grantSessions;
    uint256 public nonce;

    constructor(
        CanonBridge bridge_,
        uint256[] memory keys_,
        address curator_,
        address sovereign_,
        address[] memory sessions_,
        bytes32[] memory artifacts_
    ) {
        bridge = bridge_;
        project = bridge_.projectId();
        curator = curator_;
        sovereign = sovereign_;
        keys = keys_;
        sessions = sessions_;
        artifacts = artifacts_;
    }

    function grantCount() external view returns (uint256) {
        return grantIds.length;
    }

    function lock(uint256 seed) external {
        bytes32 a = artifacts[seed % artifacts.length];
        (bytes32 contentHash, uint64 revision, CanonBridge.Status status, bool locked,) = _edition(a);
        if (locked) return;
        if (status == CanonBridge.Status.RETIRED) return;

        uint64 next = revision + 1;
        bytes32 parent = revision == 0 ? bytes32(0) : contentHash;
        bytes32 h = keccak256(abi.encode(a, next));
        vm.prank(curator);
        try bridge.lock(a, h, parent, next, "canon/handler.md") {} catch {}
    }

    function promote(uint256 seed) external {
        bytes32 a = artifacts[seed % artifacts.length];
        vm.prank(sovereign);
        try bridge.promote(a) {} catch {}
    }

    function mint(uint256 seed) external {
        bytes32 a = artifacts[seed % artifacts.length];
        (, , CanonBridge.Status status, bool locked,) = _edition(a);
        if (!locked) return;
        if (status == CanonBridge.Status.NONE || status == CanonBridge.Status.RETIRED) return;

        address s = sessions[seed % sessions.length];
        if (bridge.isReading(a, s)) return;

        uint64 expiry = uint64(block.timestamp + 1 hours);
        bytes32 gid = keccak256(abi.encode("grant", nonce++));
        bytes32 digest = bridge.grantDigest(gid, a, s, expiry);

        bytes[] memory sigs = new bytes[](2);
        for (uint256 i; i < 2; ++i) {
            (uint8 v, bytes32 r, bytes32 sig) = vm.sign(keys[i], digest);
            sigs[i] = abi.encodePacked(r, sig, v);
        }

        try bridge.mintGrant(gid, a, s, expiry, sigs) {
            grantIds.push(gid);
            grantArtifacts.push(a);
            grantSessions.push(s);
        } catch {}
    }

    function burn(uint256 seed) external {
        if (grantIds.length == 0) return;
        uint256 i = seed % grantIds.length;
        vm.prank(grantSessions[i]);
        try bridge.burnGrant(grantIds[i], keccak256("proposal")) {} catch {}
    }

    function unlock(uint256 seed) external {
        bytes32 a = artifacts[seed % artifacts.length];
        vm.prank(sovereign);
        try bridge.unlock(a) {} catch {}
    }

    function retire(uint256 seed) external {
        bytes32 a = artifacts[seed % artifacts.length];
        vm.prank(sovereign);
        try bridge.retire(a) {} catch {}
    }

    /// @dev Fields: projectId, contentHash, parentHash, revision, status, locked, curator, uri.
    function _edition(bytes32 a)
        internal
        view
        returns (bytes32 contentHash, uint64 revision, CanonBridge.Status status, bool locked, string memory uri)
    {
        (, contentHash,, revision, status, locked,, uri) = bridge.editions(a);
    }
}

contract CanonInvariantTest is Test {
    bytes32 constant PROJECT = keccak256("BOOK-VACUA");

    address admin = makeAddr("ops");
    address sovereign = makeAddr("vacua");
    address curator = makeAddr("curator");
    address guardian = makeAddr("guardian");

    ValidatorSet set;
    CanonBridge bridge;
    CanonHandler handler;

    function setUp() public {
        uint256[] memory keys = new uint256[](3);
        keys[0] = 0xA11CE;
        keys[1] = 0xB0B;
        keys[2] = 0xC0FFEE;
        _sortByAddress(keys);

        address[] memory vals = new address[](3);
        for (uint256 i; i < 3; ++i) {
            vals[i] = vm.addr(keys[i]);
        }

        set = new ValidatorSet(admin, vals, 2);
        bridge = new CanonBridge(admin, 1 days, sovereign, curator, guardian, set, PROJECT, 64, 1 days);

        address[] memory sessions = new address[](3);
        sessions[0] = makeAddr("session-a");
        sessions[1] = makeAddr("session-b");
        sessions[2] = makeAddr("session-c");
        for (uint256 i; i < sessions.length; ++i) {
            vm.prank(curator);
            bridge.bindSession(sessions[i], PROJECT);
        }

        bytes32[] memory artifacts = new bytes32[](3);
        artifacts[0] = bytes32("scene-01");
        artifacts[1] = bytes32("scene-02");
        artifacts[2] = bytes32("note-01");

        handler = new CanonHandler(bridge, keys, curator, sovereign, sessions, artifacts);
        targetContract(address(handler));
    }

    function _sortByAddress(uint256[] memory keys) internal view {
        for (uint256 i; i < keys.length; ++i) {
            for (uint256 j = i + 1; j < keys.length; ++j) {
                if (vm.addr(keys[j]) < vm.addr(keys[i])) (keys[i], keys[j]) = (keys[j], keys[i]);
            }
        }
    }

    /// @notice A session can hold a read grant only while the edition stays in custody.
    function invariant_everyOpenGrantHasLockedEdition() public view {
        uint256 n = handler.grantCount();
        for (uint256 i; i < n; ++i) {
            (,,,,,, bool open) = bridge.grants(handler.grantIds(i));
            if (open) {
                (,,,,, bool locked,,) = bridge.editions(handler.grantArtifacts(i));
                assertTrue(locked, "open grant without a locked edition");
            }
        }
    }

    /// @notice The per-artifact counter equals the open grants the handler minted.
    function invariant_openGrantsCounterMatches() public view {
        uint256 n = handler.grantCount();
        for (uint256 i; i < n; ++i) {
            bytes32 a = handler.grantArtifacts(i);
            uint256 expected;
            for (uint256 j; j < n; ++j) {
                if (handler.grantArtifacts(j) != a) continue;
                (,,,,,, bool open) = bridge.grants(handler.grantIds(j));
                if (open) expected += 1;
            }
            assertEq(bridge.openGrants(a), expected, "openGrants counter drifted");
        }
    }

    /// @notice A retired edition is never in custody and never readable.
    function invariant_retiredIsReleased() public view {
        bytes32[3] memory ids = [bytes32("scene-01"), bytes32("scene-02"), bytes32("note-01")];
        for (uint256 i; i < ids.length; ++i) {
            (,,,, CanonBridge.Status status, bool locked,,) = bridge.editions(ids[i]);
            if (status == CanonBridge.Status.RETIRED) {
                assertFalse(locked, "retired edition still locked");
                assertEq(bridge.openGrants(ids[i]), 0, "retired edition still read");
            }
        }
    }
}
