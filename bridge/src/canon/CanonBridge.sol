// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

import {
    AccessControlDefaultAdminRules
} from "@openzeppelin/contracts/access/extensions/AccessControlDefaultAdminRules.sol";
import {Pausable} from "@openzeppelin/contracts/utils/Pausable.sol";
import {ReentrancyGuard} from "@openzeppelin/contracts/utils/ReentrancyGuard.sol";
import {EIP712} from "@openzeppelin/contracts/utils/cryptography/EIP712.sol";
import {ValidatorSet} from "../validators/ValidatorSet.sol";

/// @title CanonBridge
/// @notice Constitutional bridge for one BOOK-VACUA project. GitHub holds the text; this
///         contract holds only content hashes, labels and time-bounded read grants.
/// @dev Same safety logic as the token bridge: custody, attested delivery, replay guards,
///      a rate limit, a circuit breaker and a one-way exit. The difference is the asset:
///      a canon edition is unique, so a "lock" is one sealed revision and a "mint" is a
///      read grant for one session, not a fungible amount.
///
///      Separation of powers (see CONSTITUTION.md):
///      - sovereign: an immutable address. The only caller that can promote OPEN to LOCKED,
///        retire an edition, unlock custody or revoke a grant. No role admin can replace it.
///      - CURATOR_ROLE: records editions that already exist in GitHub, binds sessions to the
///        project. It cannot promote, unlock, retire or mint.
///      - PAUSER_ROLE: can pause new grants only. Burns stay open, so readers can always exit.
///      - validators (ValidatorSet): attest one grant digest. They cannot change status.
///      - DEFAULT_ADMIN_ROLE: parameters and roles. It cannot touch canon status or custody.
contract CanonBridge is AccessControlDefaultAdminRules, Pausable, ReentrancyGuard, EIP712 {
    bytes32 public constant CURATOR_ROLE = keccak256("CURATOR_ROLE");
    bytes32 public constant PAUSER_ROLE = keccak256("PAUSER_ROLE");

    /// @notice Status labels. The bridge never invents a LOCKED edition.
    enum Status {
        NONE,
        OPEN,
        LOCKED,
        RETIRED
    }

    struct Edition {
        bytes32 projectId;
        bytes32 contentHash;
        bytes32 parentHash;
        uint64 revision;
        Status status;
        bool locked; // held by this contract; a grant can exist only while true
        address curator;
        string uri; // repository path, never the text
    }

    struct Grant {
        bytes32 artifactId;
        bytes32 projectId;
        bytes32 contentHash;
        Status status; // label the validators attested at mint time
        address session;
        uint64 expiry;
        bool open;
    }

    bytes32 private constant GRANT_TYPEHASH = keccak256(
        "Grant(bytes32 grantId,bytes32 artifactId,bytes32 projectId,bytes32 contentHash,address session,uint64 expiry,uint8 status)"
    );

    /// @notice Hard ceiling for the grant rate limit. An admin can lower it, never raise it.
    uint256 public constant MAX_GRANTS_PER_WINDOW = 256;
    /// @notice A grant can never outlive this window, even if the admin makes a mistake.
    uint64 public constant MAX_GRANT_DURATION = 30 days;

    error ZeroAddress();
    error ZeroHash();
    error InvalidRevision();
    error AlreadyLocked();
    error NotLocked();
    error NotOpen();
    error NotReadable();
    error UnknownArtifact();
    error UnknownGrant();
    error Retired();
    error ParentMismatch(bytes32 provided, bytes32 expected);
    error ReadersPresent(uint256 open);
    error OnlySovereign();
    error SessionNotBound(address session);
    error WrongProject();
    error AlreadyReading(address session, bytes32 artifactId);
    error GrantExists(bytes32 grantId);
    error GrantClosed();
    error GrantExpired(uint64 expiry);
    error ExpiryTooLong(uint64 expiry, uint64 limit);
    error NotSession(address caller);
    error LimitTooHigh(uint256 capacity, uint256 maximum);
    error GrantLimitExceeded(uint256 available);
    error InvalidWindow();

    event EditionLocked(
        bytes32 indexed artifactId,
        bytes32 indexed projectId,
        bytes32 contentHash,
        bytes32 parentHash,
        uint64 revision,
        string uri,
        address curator
    );
    event EditionPromoted(bytes32 indexed artifactId, bytes32 contentHash, address sovereign);
    event EditionRetired(bytes32 indexed artifactId, bytes32 contentHash, address sovereign);
    event EditionUnlocked(bytes32 indexed artifactId, bytes32 contentHash, address sovereign);
    event SessionBound(address indexed session, bytes32 indexed projectId);
    event SessionUnbound(address indexed session);
    event GrantMinted(
        bytes32 indexed grantId,
        bytes32 indexed artifactId,
        address indexed session,
        bytes32 contentHash,
        Status status,
        uint64 expiry,
        bytes32 digest
    );
    event GrantBurned(bytes32 indexed grantId, bytes32 indexed artifactId, address indexed session, bytes32 proposalHash);
    event ProposalReturned(
        bytes32 indexed grantId, bytes32 indexed artifactId, address indexed session, bytes32 proposalHash
    );
    event GrantRevoked(bytes32 indexed grantId, bytes32 indexed artifactId, address indexed session);
    event GrantLimitUpdated(uint256 capacity, uint256 window);

    /// @notice The one project this deployment serves. Cross-project reads cannot be expressed.
    bytes32 public immutable projectId;
    /// @notice Vacua's key (or multisig). Immutable: no admin path can replace it.
    address public immutable sovereign;
    ValidatorSet public immutable validatorSet;

    mapping(bytes32 => Edition) public editions;
    mapping(bytes32 => uint32) public openGrants;
    mapping(bytes32 => Grant) public grants;
    mapping(address => bytes32) public sessionProject;
    mapping(address => uint32) public sessionOpenGrants;
    mapping(bytes32 => mapping(address => bool)) public openGrantOf;

    uint256 public grantCapacity;
    uint256 public grantWindow;
    uint256 private _grantAvailable;
    uint256 private _grantUpdatedAt;

    constructor(
        address admin,
        uint48 adminTransferDelay,
        address sovereign_,
        address curator,
        address pauser,
        ValidatorSet validatorSet_,
        bytes32 projectId_,
        uint256 grantCapacity_,
        uint256 grantWindow_
    ) AccessControlDefaultAdminRules(adminTransferDelay, admin) EIP712("VacuaCanonBridge", "1") {
        if (sovereign_ == address(0) || curator == address(0) || pauser == address(0)) revert ZeroAddress();
        if (address(validatorSet_) == address(0)) revert ZeroAddress();
        if (projectId_ == bytes32(0)) revert ZeroHash();
        sovereign = sovereign_;
        validatorSet = validatorSet_;
        projectId = projectId_;
        _grantRole(CURATOR_ROLE, curator);
        _grantRole(PAUSER_ROLE, pauser);
        _setGrantLimit(grantCapacity_, grantWindow_);
    }

    // ------------------------------------------------------------------ canon

    /// @notice Record one sealed revision that already exists in GitHub. The bridge takes custody.
    /// @dev A new revision must name the previous content hash. This blocks a silent replacement.
    ///      A curator can only create OPEN editions. LOCKED needs the sovereign.
    function lock(bytes32 artifactId, bytes32 contentHash, bytes32 parentHash, uint64 revision, string calldata uri)
        external
        onlyRole(CURATOR_ROLE)
    {
        if (artifactId == bytes32(0) || contentHash == bytes32(0)) revert ZeroHash();
        if (revision == 0) revert InvalidRevision();

        Edition storage e = editions[artifactId];
        if (e.locked) revert AlreadyLocked();

        if (e.revision == 0) {
            if (revision != 1) revert InvalidRevision();
            if (parentHash != bytes32(0)) revert ParentMismatch(parentHash, bytes32(0));
        } else {
            if (e.status == Status.RETIRED) revert Retired();
            if (revision != e.revision + 1) revert InvalidRevision();
            if (parentHash != e.contentHash) revert ParentMismatch(parentHash, e.contentHash);
        }

        e.projectId = projectId;
        e.contentHash = contentHash;
        e.parentHash = parentHash;
        e.revision = revision;
        e.status = Status.OPEN;
        e.locked = true;
        e.curator = msg.sender;
        e.uri = uri;

        emit EditionLocked(artifactId, projectId, contentHash, parentHash, revision, uri, msg.sender);
    }

    /// @notice Mark an OPEN edition as LOCKED canon. Only the sovereign can do this.
    function promote(bytes32 artifactId) external {
        if (msg.sender != sovereign) revert OnlySovereign();
        Edition storage e = editions[artifactId];
        if (e.revision == 0) revert UnknownArtifact();
        if (!e.locked) revert NotLocked();
        if (e.status != Status.OPEN) revert NotOpen();
        e.status = Status.LOCKED;
        emit EditionPromoted(artifactId, e.contentHash, msg.sender);
    }

    /// @notice Retire an edition. It can never be read or locked again.
    function retire(bytes32 artifactId) external {
        if (msg.sender != sovereign) revert OnlySovereign();
        Edition storage e = editions[artifactId];
        if (e.revision == 0) revert UnknownArtifact();
        if (e.status == Status.RETIRED) revert Retired();
        uint32 readers = openGrants[artifactId];
        if (readers != 0) revert ReadersPresent(readers);
        e.status = Status.RETIRED;
        e.locked = false;
        emit EditionRetired(artifactId, e.contentHash, msg.sender);
    }

    /// @notice Release custody back to GitHub. The record and its status stay.
    function unlock(bytes32 artifactId) external {
        if (msg.sender != sovereign) revert OnlySovereign();
        Edition storage e = editions[artifactId];
        if (e.revision == 0) revert UnknownArtifact();
        if (!e.locked) revert NotLocked();
        uint32 readers = openGrants[artifactId];
        if (readers != 0) revert ReadersPresent(readers);
        e.locked = false;
        emit EditionUnlocked(artifactId, e.contentHash, msg.sender);
    }

    // ----------------------------------------------------------------- access

    /// @notice Bind one session key to this project. A session can read only this project.
    function bindSession(address session, bytes32 projectId_) external onlyRole(CURATOR_ROLE) {
        if (session == address(0)) revert ZeroAddress();
        if (projectId_ != projectId) revert WrongProject();
        if (sessionOpenGrants[session] != 0) revert ReadersPresent(sessionOpenGrants[session]);
        sessionProject[session] = projectId_;
        emit SessionBound(session, projectId_);
    }

    /// @notice Remove a session binding. It cannot be rebound while a grant is open.
    function unbindSession(address session) external onlyRole(CURATOR_ROLE) {
        if (session == address(0)) revert ZeroAddress();
        if (sessionOpenGrants[session] != 0) revert ReadersPresent(sessionOpenGrants[session]);
        sessionProject[session] = bytes32(0);
        emit SessionUnbound(session);
    }

    /// @notice Mint one read grant. Anyone can relay; the M-of-N signatures carry the authority.
    /// @dev Validators sign the grant digest, which binds grant ID, artifact, project, content hash,
    ///      session, expiry and the status label. A later promote changes the digest and voids an
    ///      old OPEN attestation.
    function mintGrant(bytes32 grantId, bytes32 artifactId, address session, uint64 expiry, bytes[] calldata signatures)
        external
        nonReentrant
        whenNotPaused
    {
        if (grantId == bytes32(0)) revert ZeroHash();
        if (session == address(0)) revert ZeroAddress();

        Edition storage e = editions[artifactId];
        if (!e.locked) revert NotLocked();
        if (e.status == Status.NONE || e.status == Status.RETIRED) revert NotReadable();

        if (grants[grantId].artifactId != bytes32(0)) revert GrantExists(grantId);
        if (sessionProject[session] != projectId) revert SessionNotBound(session);
        if (openGrantOf[artifactId][session]) revert AlreadyReading(session, artifactId);
        uint64 maxExpiry = uint64(block.timestamp) + MAX_GRANT_DURATION;
        if (expiry <= block.timestamp) revert GrantExpired(expiry);
        if (expiry > maxExpiry) revert ExpiryTooLong(expiry, maxExpiry);

        bytes32 digest = grantDigest(grantId, artifactId, session, expiry);
        validatorSet.verify(digest, signatures);
        _consumeGrant();

        grants[grantId] = Grant({
            artifactId: artifactId,
            projectId: projectId,
            contentHash: e.contentHash,
            status: e.status,
            session: session,
            expiry: expiry,
            open: true
        });
        openGrants[artifactId] += 1;
        sessionOpenGrants[session] += 1;
        openGrantOf[artifactId][session] = true;

        emit GrantMinted(grantId, artifactId, session, e.contentHash, e.status, expiry, digest);
    }

    /// @notice Close a grant and return a proposal hash. The proposal stays OPEN; it is not canon.
    /// @dev Callable by the session even while paused, so a reader can always exit.
    function burnGrant(bytes32 grantId, bytes32 proposalHash) external nonReentrant {
        Grant storage g = grants[grantId];
        if (g.artifactId == bytes32(0)) revert UnknownGrant();
        if (!g.open) revert GrantClosed();
        if (msg.sender != g.session) revert NotSession(msg.sender);
        _close(grantId);
        emit GrantBurned(grantId, g.artifactId, g.session, proposalHash);
        if (proposalHash != bytes32(0)) {
            emit ProposalReturned(grantId, g.artifactId, g.session, proposalHash);
        }
    }

    /// @notice Emergency close by the sovereign. Use when a session key leaks.
    function revokeGrant(bytes32 grantId) external {
        if (msg.sender != sovereign) revert OnlySovereign();
        Grant storage g = grants[grantId];
        if (g.artifactId == bytes32(0)) revert UnknownGrant();
        if (!g.open) revert GrantClosed();
        _close(grantId);
        emit GrantRevoked(grantId, g.artifactId, g.session);
    }

    // ----------------------------------------------------------------- params

    function pause() external onlyRole(PAUSER_ROLE) {
        _pause();
    }

    function unpause() external onlyRole(DEFAULT_ADMIN_ROLE) {
        _unpause();
    }

    /// @notice Change the grant budget. The bucket keeps its level; it does not refill.
    function setGrantLimit(uint256 capacity, uint256 window) external onlyRole(DEFAULT_ADMIN_ROLE) {
        if (capacity > MAX_GRANTS_PER_WINDOW) revert LimitTooHigh(capacity, MAX_GRANTS_PER_WINDOW);
        _setGrantLimit(capacity, window);
    }

    function grantAvailable() public view returns (uint256) {
        uint256 elapsed = block.timestamp - _grantUpdatedAt;
        uint256 refill = (grantCapacity * elapsed) / grantWindow;
        uint256 next = _grantAvailable + refill;
        return next > grantCapacity ? grantCapacity : next;
    }

    // ------------------------------------------------------------------ views

    /// @notice EIP-712 digest validators sign for `grantId` against the edition's current state.
    function grantDigest(bytes32 grantId, bytes32 artifactId, address session, uint64 expiry)
        public
        view
        returns (bytes32)
    {
        Edition storage e = editions[artifactId];
        return _hashTypedDataV4(
            keccak256(
                abi.encode(
                    GRANT_TYPEHASH, grantId, artifactId, projectId, e.contentHash, session, expiry, uint8(e.status)
                )
            )
        );
    }

    function isReading(bytes32 artifactId, address session) external view returns (bool) {
        return openGrantOf[artifactId][session];
    }

    // --------------------------------------------------------------- internal

    function _close(bytes32 grantId) private {
        Grant storage g = grants[grantId];
        g.open = false;
        openGrants[g.artifactId] -= 1;
        sessionOpenGrants[g.session] -= 1;
        openGrantOf[g.artifactId][g.session] = false;
    }

    function _consumeGrant() private {
        uint256 available = grantAvailable();
        if (available == 0) revert GrantLimitExceeded(0);
        _grantAvailable = available - 1;
        _grantUpdatedAt = block.timestamp;
    }

    function _setGrantLimit(uint256 capacity, uint256 window) private {
        if (window == 0) revert InvalidWindow();
        if (capacity > MAX_GRANTS_PER_WINDOW) revert LimitTooHigh(capacity, MAX_GRANTS_PER_WINDOW);
        uint256 available = grantWindow == 0 ? capacity : grantAvailable();
        if (available > capacity) available = capacity;
        grantCapacity = capacity;
        grantWindow = window;
        _grantAvailable = available;
        _grantUpdatedAt = block.timestamp;
        emit GrantLimitUpdated(capacity, window);
    }
}
