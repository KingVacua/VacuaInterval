// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

import {Test} from "forge-std/Test.sol";
import {IAccessControl} from "@openzeppelin/contracts/access/IAccessControl.sol";
import {Pausable} from "@openzeppelin/contracts/utils/Pausable.sol";
import {CanonBridge} from "../src/canon/CanonBridge.sol";
import {ValidatorSet} from "../src/validators/ValidatorSet.sol";

contract CanonBridgeTest is Test {
    bytes32 constant PROJECT = keccak256("BOOK-VACUA");
    bytes32 constant OTHER_PROJECT = keccak256("BOOK-GRAPHIC");
    uint256 constant CAP = 8;
    uint256 constant WINDOW = 1 days;

    address admin = makeAddr("ops-multisig");
    address sovereign = makeAddr("vacua");
    address curator = makeAddr("curator");
    address guardian = makeAddr("guardian");
    address alice = makeAddr("alice");
    address bob = makeAddr("bob");

    uint256[] pks;
    address[] vals;

    ValidatorSet set;
    CanonBridge bridge;

    function setUp() public {
        uint256[3] memory raw = [uint256(0xA11CE), 0xB0B, 0xC0FFEE];
        for (uint256 i; i < 3; ++i) {
            pks.push(raw[i]);
        }
        _sortKeys();
        for (uint256 i; i < 3; ++i) {
            vals.push(vm.addr(pks[i]));
        }

        set = new ValidatorSet(admin, vals, 2);
        bridge = new CanonBridge(admin, 1 days, sovereign, curator, guardian, set, PROJECT, CAP, WINDOW);

        vm.prank(curator);
        bridge.bindSession(alice, PROJECT);
        vm.prank(curator);
        bridge.bindSession(bob, PROJECT);
    }

    // --------------------------------------------------------------- helpers

    function _sortKeys() internal {
        for (uint256 i; i < pks.length; ++i) {
            for (uint256 j = i + 1; j < pks.length; ++j) {
                if (vm.addr(pks[j]) < vm.addr(pks[i])) (pks[i], pks[j]) = (pks[j], pks[i]);
            }
        }
    }

    function _hash(bytes32 id, uint64 revision) internal pure returns (bytes32) {
        return keccak256(abi.encode(id, revision));
    }

    function _lock(bytes32 id) internal returns (bytes32 h) {
        h = _hash(id, 1);
        vm.prank(curator);
        bridge.lock(id, h, bytes32(0), 1, "canon/scene-01.md");
    }

    function _mintSigs(bytes32 grantId, bytes32 artifactId, address session, uint64 expiry)
        internal
        view
        returns (bytes[] memory sigs)
    {
        bytes32 digest = bridge.grantDigest(grantId, artifactId, session, expiry);
        sigs = new bytes[](2);
        for (uint256 i; i < 2; ++i) {
            (uint8 v, bytes32 r, bytes32 s) = vm.sign(pks[i], digest);
            sigs[i] = abi.encodePacked(r, s, v);
        }
    }

    function _mint(bytes32 grantId, bytes32 artifactId, address session) internal {
        uint64 expiry = uint64(block.timestamp + 1 days);
        bytes[] memory sigs = _mintSigs(grantId, artifactId, session, expiry);
        bridge.mintGrant(grantId, artifactId, session, expiry, sigs);
    }

    function _lockAndPromote(bytes32 id) internal {
        _lock(id);
        vm.prank(sovereign);
        bridge.promote(id);
    }

    // ------------------------------------------------------------- lock

    function test_lock_genesisRecordsOpenEdition() public {
        bytes32 h = _lock(bytes32("scene-01"));
        CanonBridge.Edition memory e = _edition(bytes32("scene-01"));
        assertEq(e.contentHash, h);
        assertEq(e.revision, 1);
        assertEq(uint8(e.status), uint8(CanonBridge.Status.OPEN));
        assertTrue(e.locked);
        assertEq(e.projectId, PROJECT);
    }

    function test_lock_onlyCurator() public {
        bytes32 role = bridge.CURATOR_ROLE();
        vm.prank(alice);
        vm.expectRevert(abi.encodeWithSelector(IAccessControl.AccessControlUnauthorizedAccount.selector, alice, role));
        bridge.lock(bytes32("scene-01"), keccak256("h"), bytes32(0), 1, "canon/scene-01.md");
    }

    function test_lock_revisionTwoNeedsParentHash() public {
        bytes32 id = bytes32("scene-01");
        bytes32 h1 = _lock(id);
        vm.prank(sovereign);
        bridge.unlock(id);

        vm.prank(curator);
        vm.expectRevert(abi.encodeWithSelector(CanonBridge.ParentMismatch.selector, keccak256("wrong"), h1));
        bridge.lock(id, _hash(id, 2), keccak256("wrong"), 2, "canon/scene-01.md");

        vm.prank(curator);
        vm.expectRevert(abi.encodeWithSelector(CanonBridge.InvalidRevision.selector));
        bridge.lock(id, _hash(id, 3), h1, 3, "canon/scene-01.md");
    }

    function test_lock_nextRevisionAfterUnlock() public {
        bytes32 id = bytes32("scene-01");
        bytes32 h1 = _lock(id);
        vm.prank(sovereign);
        bridge.unlock(id);

        bytes32 h2 = _hash(id, 2);
        vm.prank(curator);
        bridge.lock(id, h2, h1, 2, "canon/scene-01.md");
        assertEq(_edition(id).contentHash, h2);
        assertEq(_edition(id).parentHash, h1);
        assertEq(_edition(id).revision, 2);
    }

    function test_lock_twiceReverts() public {
        bytes32 id = bytes32("scene-01");
        _lock(id);
        vm.prank(curator);
        vm.expectRevert(CanonBridge.AlreadyLocked.selector);
        bridge.lock(id, keccak256("h2"), _hash(id, 1), 1, "canon/scene-01.md");
    }

    function test_lock_emptyArtifactOrHashReverts() public {
        vm.startPrank(curator);
        vm.expectRevert(CanonBridge.ZeroHash.selector);
        bridge.lock(bytes32(0), keccak256("h"), bytes32(0), 1, "");
        vm.expectRevert(CanonBridge.ZeroHash.selector);
        bridge.lock(bytes32("a"), bytes32(0), bytes32(0), 1, "");
        vm.stopPrank();
    }

    // ----------------------------------------------------------- promote

    function test_promote_onlySovereign() public {
        bytes32 id = bytes32("scene-01");
        _lock(id);
        vm.prank(curator);
        vm.expectRevert(CanonBridge.OnlySovereign.selector);
        bridge.promote(id);
        vm.prank(admin);
        vm.expectRevert(CanonBridge.OnlySovereign.selector);
        bridge.promote(id);
    }

    function test_promote_marksLockedCanon() public {
        bytes32 id = bytes32("scene-01");
        _lock(id);
        vm.prank(sovereign);
        bridge.promote(id);
        assertEq(uint8(_edition(id).status), uint8(CanonBridge.Status.LOCKED));
    }

    function test_promote_requiresCustody() public {
        bytes32 id = bytes32("scene-01");
        _lock(id);
        vm.prank(sovereign);
        bridge.unlock(id);
        vm.prank(sovereign);
        vm.expectRevert(CanonBridge.NotLocked.selector);
        bridge.promote(id);
    }

    // -------------------------------------------------------------- mint

    function test_mintGrant_withQuorum() public {
        bytes32 id = bytes32("scene-01");
        _lockAndPromote(id);
        bytes32 gid = keccak256("grant-1");
        _mint(gid, id, alice);

        (bytes32 artifactId,,, CanonBridge.Status status, address session,, bool open) = _grant(gid);
        assertEq(artifactId, id);
        assertEq(uint8(status), uint8(CanonBridge.Status.LOCKED));
        assertEq(session, alice);
        assertTrue(open);
        assertEq(bridge.openGrants(id), 1);
        assertEq(bridge.sessionOpenGrants(alice), 1);
        assertTrue(bridge.isReading(id, alice));
    }

    function test_mintGrant_needsBoundSession() public {
        bytes32 id = bytes32("scene-01");
        _lockAndPromote(id);
        address stranger = makeAddr("stranger");
        uint64 expiry = uint64(block.timestamp + 1 days);
        bytes[] memory sigs = _mintSigs(keccak256("g"), id, stranger, expiry);
        vm.expectRevert(abi.encodeWithSelector(CanonBridge.SessionNotBound.selector, stranger));
        bridge.mintGrant(keccak256("g"), id, stranger, expiry, sigs);
    }

    function test_mintGrant_rejectsSecondOpenGrantForSameSession() public {
        bytes32 id = bytes32("scene-01");
        _lockAndPromote(id);
        _mint(keccak256("g1"), id, alice);
        uint64 expiry = uint64(block.timestamp + 1 days);
        bytes[] memory sigs = _mintSigs(keccak256("g2"), id, alice, expiry);
        vm.expectRevert(abi.encodeWithSelector(CanonBridge.AlreadyReading.selector, alice, id));
        bridge.mintGrant(keccak256("g2"), id, alice, expiry, sigs);
    }

    function test_mintGrant_replayRejected() public {
        bytes32 id = bytes32("scene-01");
        _lockAndPromote(id);
        bytes32 gid = keccak256("g1");
        _mint(gid, id, alice);
        uint64 expiry = uint64(block.timestamp + 1 days);
        bytes[] memory sigs = _mintSigs(gid, id, bob, expiry);
        vm.expectRevert(abi.encodeWithSelector(CanonBridge.GrantExists.selector, gid));
        bridge.mintGrant(gid, id, bob, expiry, sigs);
    }

    function test_mintGrant_expiryBounds() public {
        bytes32 id = bytes32("scene-01");
        _lockAndPromote(id);

        uint64 past = uint64(block.timestamp - 1);
        bytes[] memory sigs = _mintSigs(keccak256("g1"), id, alice, past);
        vm.expectRevert(abi.encodeWithSelector(CanonBridge.GrantExpired.selector, past));
        bridge.mintGrant(keccak256("g1"), id, alice, past, sigs);

        uint64 tooLong = uint64(block.timestamp + 31 days);
        bytes[] memory sigs2 = _mintSigs(keccak256("g2"), id, alice, tooLong);
        vm.expectRevert(
            abi.encodeWithSelector(
                CanonBridge.ExpiryTooLong.selector, tooLong, uint64(block.timestamp) + bridge.MAX_GRANT_DURATION()
            )
        );
        bridge.mintGrant(keccak256("g2"), id, alice, tooLong, sigs2);
    }

    function test_mintGrant_unlockedEditionCannotBeRead() public {
        bytes32 id = bytes32("scene-01");
        _lock(id);
        vm.prank(sovereign);
        bridge.unlock(id);
        uint64 expiry = uint64(block.timestamp + 1 days);
        bytes[] memory sigs = _mintSigs(keccak256("g1"), id, alice, expiry);
        vm.expectRevert(CanonBridge.NotLocked.selector);
        bridge.mintGrant(keccak256("g1"), id, alice, expiry, sigs);
    }

    function test_mintGrant_statusLabelIsBound() public {
        bytes32 id = bytes32("scene-01");
        _lock(id);
        uint64 expiry = uint64(block.timestamp + 1 days);
        bytes[] memory openSigs = _mintSigs(keccak256("g1"), id, alice, expiry);

        // The sovereign promotes after the validators signed the OPEN label.
        vm.prank(sovereign);
        bridge.promote(id);

        vm.expectRevert();
        bridge.mintGrant(keccak256("g1"), id, alice, expiry, openSigs);

        // A fresh signature over the LOCKED label works.
        _mint(keccak256("g2"), id, alice);
    }

    // -------------------------------------------------------------- burn

    function test_burn_onlySession_andFreesSlot() public {
        bytes32 id = bytes32("scene-01");
        _lockAndPromote(id);
        bytes32 gid = keccak256("g1");
        _mint(gid, id, alice);

        vm.prank(bob);
        vm.expectRevert(abi.encodeWithSelector(CanonBridge.NotSession.selector, bob));
        bridge.burnGrant(gid, bytes32(0));

        bytes32 proposal = keccak256("proposal-1");
        vm.expectEmit(true, true, true, true, address(bridge));
        emit CanonBridge.ProposalReturned(gid, id, alice, proposal);
        vm.prank(alice);
        bridge.burnGrant(gid, proposal);

        assertEq(bridge.openGrants(id), 0);
        assertEq(bridge.sessionOpenGrants(alice), 0);
        assertFalse(bridge.isReading(id, alice));
        vm.prank(alice);
        vm.expectRevert(CanonBridge.GrantClosed.selector);
        bridge.burnGrant(gid, bytes32(0));
    }

    // ------------------------------------------------------ unlock / retire

    function test_unlock_blockedWhileReaderPresent() public {
        bytes32 id = bytes32("scene-01");
        _lockAndPromote(id);
        bytes32 gid = keccak256("g1");
        _mint(gid, id, alice);

        vm.prank(sovereign);
        vm.expectRevert(abi.encodeWithSelector(CanonBridge.ReadersPresent.selector, 1));
        bridge.unlock(id);

        vm.prank(alice);
        bridge.burnGrant(gid, bytes32(0));

        vm.prank(sovereign);
        bridge.unlock(id);
        assertFalse(_edition(id).locked);
    }

    function test_unlock_onlySovereign() public {
        bytes32 id = bytes32("scene-01");
        _lock(id);
        vm.prank(curator);
        vm.expectRevert(CanonBridge.OnlySovereign.selector);
        bridge.unlock(id);
        vm.prank(admin);
        vm.expectRevert(CanonBridge.OnlySovereign.selector);
        bridge.unlock(id);
    }

    function test_retire_releasesCustodyAndBlocksRelock() public {
        bytes32 id = bytes32("scene-01");
        _lockAndPromote(id);
        vm.prank(sovereign);
        bridge.retire(id);
        assertEq(uint8(_edition(id).status), uint8(CanonBridge.Status.RETIRED));
        assertFalse(_edition(id).locked);

        vm.prank(curator);
        vm.expectRevert(CanonBridge.Retired.selector);
        bridge.lock(id, keccak256("h2"), _hash(id, 1), 2, "canon/scene-01.md");
    }

    function test_retire_blockedWhileReaderPresent() public {
        bytes32 id = bytes32("scene-01");
        _lockAndPromote(id);
        _mint(keccak256("g1"), id, alice);
        vm.prank(sovereign);
        vm.expectRevert(abi.encodeWithSelector(CanonBridge.ReadersPresent.selector, 1));
        bridge.retire(id);
    }

    // ----------------------------------------------------------- revoke

    function test_revokeGrant_onlySovereign() public {
        bytes32 id = bytes32("scene-01");
        _lockAndPromote(id);
        bytes32 gid = keccak256("g1");
        _mint(gid, id, alice);

        vm.prank(guardian);
        vm.expectRevert(CanonBridge.OnlySovereign.selector);
        bridge.revokeGrant(gid);

        vm.prank(sovereign);
        bridge.revokeGrant(gid);
        assertEq(bridge.openGrants(id), 0);
        vm.prank(alice);
        vm.expectRevert(CanonBridge.GrantClosed.selector);
        bridge.burnGrant(gid, bytes32(0));
    }

    // ------------------------------------------------------ session binding

    function test_bindSession_wrongProjectReverts() public {
        vm.prank(curator);
        vm.expectRevert(CanonBridge.WrongProject.selector);
        bridge.bindSession(makeAddr("new"), OTHER_PROJECT);
    }

    function test_bindSession_cannotRebindWhileReading() public {
        bytes32 id = bytes32("scene-01");
        _lockAndPromote(id);
        _mint(keccak256("g1"), id, alice);
        vm.prank(curator);
        vm.expectRevert(abi.encodeWithSelector(CanonBridge.ReadersPresent.selector, 1));
        bridge.unbindSession(alice);
    }

    // -------------------------------------------------------------- pause

    function test_pause_stopsMints_keepsBurnOpen() public {
        bytes32 id = bytes32("scene-01");
        _lockAndPromote(id);
        bytes32 gid = keccak256("g1");
        _mint(gid, id, alice);

        vm.prank(guardian);
        bridge.pause();

        uint64 expiry = uint64(block.timestamp + 1 days);
        bytes[] memory sigs = _mintSigs(keccak256("g2"), id, bob, expiry);
        vm.expectRevert(Pausable.EnforcedPause.selector);
        bridge.mintGrant(keccak256("g2"), id, bob, expiry, sigs);

        // The reader can still exit while paused.
        vm.prank(alice);
        bridge.burnGrant(gid, bytes32(0));

        vm.prank(guardian);
        vm.expectRevert(
            abi.encodeWithSelector(IAccessControl.AccessControlUnauthorizedAccount.selector, guardian, bytes32(0))
        );
        bridge.unpause();

        vm.prank(admin);
        bridge.unpause();
        _mint(keccak256("g3"), id, bob);
    }

    // ---------------------------------------------------------- rate limit

    function test_grantLimit_enforcedAndRefills() public {
        bytes32 a = bytes32("scene-01");
        bytes32 b = bytes32("scene-02");
        _lockAndPromote(a);
        _lockAndPromote(b);

        vm.prank(admin);
        bridge.setGrantLimit(2, WINDOW);

        _mint(keccak256("g1"), a, alice);
        _mint(keccak256("g2"), b, bob);
        assertEq(bridge.grantAvailable(), 0);

        uint64 expiry = uint64(block.timestamp + 1 days);
        bytes32 g3 = keccak256("g3");
        bytes[] memory sigs = _mintSigs(g3, a, bob, expiry);
        vm.expectRevert(abi.encodeWithSelector(CanonBridge.GrantLimitExceeded.selector, 0));
        bridge.mintGrant(g3, a, bob, expiry, sigs);

        vm.warp(block.timestamp + WINDOW / 2);
        assertEq(bridge.grantAvailable(), 1);
        _mint(keccak256("g4"), a, bob);
    }

    function test_setGrantLimit_ceilingAndNoRefill() public {
        uint256 max = bridge.MAX_GRANTS_PER_WINDOW();
        vm.prank(admin);
        vm.expectRevert(abi.encodeWithSelector(CanonBridge.LimitTooHigh.selector, 257, max));
        bridge.setGrantLimit(257, WINDOW);

        vm.prank(admin);
        vm.expectRevert(CanonBridge.InvalidWindow.selector);
        bridge.setGrantLimit(4, 0);

        vm.prank(alice);
        vm.expectRevert(
            abi.encodeWithSelector(IAccessControl.AccessControlUnauthorizedAccount.selector, alice, bytes32(0))
        );
        bridge.setGrantLimit(4, WINDOW);
    }

    // -------------------------------------------------------------- views

    function _edition(bytes32 id) internal view returns (CanonBridge.Edition memory e) {
        (
            e.projectId,
            e.contentHash,
            e.parentHash,
            e.revision,
            e.status,
            e.locked,
            e.curator,
            e.uri
        ) = bridge.editions(id);
    }

    function _grant(bytes32 gid)
        internal
        view
        returns (bytes32 artifactId, bytes32 project, bytes32 contentHash, CanonBridge.Status status, address session, uint64 expiry, bool open)
    {
        (artifactId, project, contentHash, status, session, expiry, open) = bridge.grants(gid);
    }
}
