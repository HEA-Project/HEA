"""Integrated HEA runtime facade for local, bounded subsystem orchestration."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import logging
from pathlib import Path

from hea.acp import ACPEngine, Candidate, CycleReport
from hea.avatar import (AvatarBackend, AvatarRenderReceipt, AvatarService, ExpressionMapper, ExpressionSmoother, Viseme, viseme_blend_shapes)
from hea.chat import ChatEngine, ChatReply, ChatSession, ChatSettings
from hea.core import Event, EventBusError, EventContract, HEAConfig, Host, HostState, ModuleManifest
from hea.core.logging import configure_logging
from hea.desktop import (
    LorkspaceModule, LRMM, WorkspacePerceptionBridge, WorkspacePerceptionResult,
    WorkspaceSignalRule, register_desktop_modules,
)
from hea.efes.core.episode_manager import EpisodeManager
from hea.efes.core.profiles import ProfileDefinition
from hea.efes import (
    AffectEngine,
    AffectSnapshot,
    AppraisalInput,
    EncryptedMemoryAffectPersistence,
    EFESStatePersistence,
    ArbitrationResult,
    ProposalInbox,
    ProposalReviewStatus,
    AffectiveRepresentation,
    RegulationRunResult,
    OperationalNeedRunResult,
    EFESIntegrationKind,
)
from hea.efes.host import ProposalReviewerCredential
from hea.identity import (
    IdentityClaim,
    IdentityEngine,
    IdentityPolicy,
    IdentityProposal,
    IdentityAssessment,
)
from hea.llm import LLMBackend, LLMService
from hea.memory import EncryptedMemoryStore
from hea.security import (
    ExecutionApprovalCredential, ExecutionRequest, HashChainAuditLog,
)
from hea.vision import (
    VisionBackend, VisionImageConfig, PillowImageLoader, VisionResult, VisionService,
)
from hea.speech import (
    STTBackend, TTSBackend, VADBackend, SpeechArtifact, Transcript, VADResult,
    TurnController, TurnReason, TurnState, TurnTransition,
    SpeechPipeline, SpeechPipelineConfig, SpeechPipelineReport,
)


class RuntimeErrorHEA(RuntimeError):
    """Base error for integrated runtime lifecycle and feature availability."""


class RuntimeState(str, Enum):
    CREATED = "CREATED"
    RUNNING = "RUNNING"
    STOPPED = "STOPPED"
    FAILED = "FAILED"


@dataclass(frozen=True, slots=True)
class RuntimeFeatures:
    llm: bool
    chat: bool
    memory: bool
    efes: bool
    efes_persistence: bool
    acp: bool
    identity: bool
    stt: bool
    tts: bool
    vad: bool
    speech_pipeline: bool
    avatar: bool
    vision: bool
    proposal_inbox: bool
    efes_state_persistence: bool
    efes_integration: bool
    efes_integration_persistence: bool
    lm: bool = False
    lrmm: bool = False
    workspace_perception: bool = False


class _ReadyModule:
    """Lifecycle marker for an already-constructed, injected runtime service.

    The module manager tracks readiness and deterministic dependency order; the
    actual service methods remain owned by HEARuntime and are never dynamically
    imported from a filesystem path.
    """

    def __init__(self, module_id: str) -> None:
        self.module_id = module_id
        self.running = False

    async def start(self, context) -> None:
        if self.running:
            raise RuntimeError(f"{self.module_id} is already running")
        self.running = True
        context.logger.info("Runtime service ready", extra={"module_id": self.module_id})

    async def stop(self) -> None:
        self.running = False


class HEARuntime:
    """Single-use integration facade for HEA's implemented local subsystems.

    LLM, memory and ACP are dependency-injected. No model, memory database,
    external capability or autonomous background loop is created implicitly.
    """

    def __init__(
        self,
        config: HEAConfig,
        *,
        llm_backend: LLMBackend | None = None,
        memory: EncryptedMemoryStore | None = None,
        acp: ACPEngine | None = None,
        identity_policy: IdentityPolicy | None = None,
        chat_settings: ChatSettings | None = None,
        stt_backend: STTBackend | None = None,
        tts_backend: TTSBackend | None = None,
        vad_backend: VADBackend | None = None,
        persist_efes: bool = False,
        close_memory_on_stop: bool = False,
        audit_log: HashChainAuditLog | None = None,
        logger: logging.Logger | None = None,
        speech_pipeline_config: SpeechPipelineConfig | None = None,
        avatar_backend: AvatarBackend | None = None,
        avatar_mapper: ExpressionMapper | None = None,
        avatar_smoother: ExpressionSmoother | None = None,
        vision_backend: VisionBackend | None = None,
        vision_image_config: VisionImageConfig | None = None,
        proposal_inbox: ProposalInbox | None = None,
        efes_state_persistence: EFESStatePersistence | None = None,
        efes_integration: bool = False,
        efes_integration_persistence: EFESStatePersistence | None = None,
        workspace_module: LorkspaceModule | None = None,
        cursor_module: LRMM | None = None,
        workspace_perception: bool = False,
        workspace_signal_rules: tuple[WorkspaceSignalRule, ...] = (),
        workspace_profiles: tuple[ProfileDefinition, ...] | None = None,
        workspace_episode_manager: EpisodeManager | None = None,
        workspace_allow_custom_vision: bool = False,
    ) -> None:
        if not isinstance(config, HEAConfig):
            raise TypeError("config must be an HEAConfig")
        if workspace_module is not None and not isinstance(workspace_module, LorkspaceModule):
            raise TypeError("workspace_module must be a LorkspaceModule or None")
        if cursor_module is not None and not isinstance(cursor_module, LRMM):
            raise TypeError("cursor_module must be an LRMM or None")
        if (workspace_module is None) != (cursor_module is None):
            raise ValueError("workspace_module and cursor_module must be supplied together")
        if cursor_module is not None and cursor_module.lm is not workspace_module:
            raise ValueError("cursor_module must reference workspace_module")
        if not isinstance(workspace_perception, bool) or not isinstance(workspace_allow_custom_vision, bool):
            raise TypeError("workspace perception switches must be booleans")
        if workspace_perception and (workspace_module is None or vision_backend is None):
            raise ValueError("workspace_perception requires desktop modules and vision_backend")
        if not workspace_perception and (
            workspace_signal_rules or workspace_profiles is not None
            or workspace_episode_manager is not None or workspace_allow_custom_vision
        ):
            raise ValueError("workspace perception options require workspace_perception=True")
        if llm_backend is not None and not callable(getattr(llm_backend, "generate", None)):
            raise TypeError("llm_backend must implement async generate(request)")
        if memory is not None and not isinstance(memory, EncryptedMemoryStore):
            raise TypeError("memory must be an EncryptedMemoryStore or None")
        if acp is not None and not isinstance(acp, ACPEngine):
            raise TypeError("acp must be an ACPEngine or None")
        if stt_backend is not None and not callable(getattr(stt_backend, "transcribe", None)):
            raise TypeError("stt_backend must implement async transcribe(audio_path)")
        if tts_backend is not None and not callable(getattr(tts_backend, "synthesize", None)):
            raise TypeError("tts_backend must implement async synthesize(text, output_path)")
        if vad_backend is not None and not callable(getattr(vad_backend, "detect", None)):
            raise TypeError("vad_backend must implement async detect(audio_path)")
        if avatar_backend is not None and not callable(getattr(avatar_backend, "apply", None)):
            raise TypeError("avatar_backend must implement apply(frame)")
        if vision_backend is not None and not callable(getattr(vision_backend, "analyze", None)):
            raise TypeError("vision_backend must implement async analyze(image, prompt)")
        if vision_image_config is not None and not isinstance(vision_image_config, VisionImageConfig):
            raise TypeError("vision_image_config must be VisionImageConfig or None")
        if vision_backend is None and vision_image_config is not None:
            raise ValueError("vision_image_config requires a configured vision_backend")
        if proposal_inbox is not None and not isinstance(proposal_inbox, ProposalInbox):
            raise TypeError("proposal_inbox must be a ProposalInbox or None")
        if efes_state_persistence is not None and not isinstance(
            efes_state_persistence, EFESStatePersistence
        ):
            raise TypeError(
                "efes_state_persistence must be an EFESStatePersistence or None"
            )
        if efes_state_persistence is not None and proposal_inbox is None:
            raise ValueError(
                "efes_state_persistence requires a configured proposal_inbox in this release"
            )
        if efes_integration_persistence is not None and not isinstance(
            efes_integration_persistence, EFESStatePersistence
        ):
            raise TypeError(
                "efes_integration_persistence must be an EFESStatePersistence or None"
            )
        if not isinstance(efes_integration, bool):
            raise TypeError("efes_integration must be a boolean")
        if efes_integration_persistence is not None and not efes_integration:
            raise ValueError(
                "efes_integration_persistence requires efes_integration=True"
            )
        if identity_policy is not None and not isinstance(identity_policy, IdentityPolicy):
            raise TypeError("identity_policy must be an IdentityPolicy or None")
        if chat_settings is not None and not isinstance(chat_settings, ChatSettings):
            raise TypeError("chat_settings must be ChatSettings or None")
        if not isinstance(persist_efes, bool) or not isinstance(close_memory_on_stop, bool):
            raise TypeError("persist_efes and close_memory_on_stop must be booleans")
        if persist_efes and memory is None:
            raise ValueError("persist_efes=True requires an unlocked EncryptedMemoryStore")
        if close_memory_on_stop and memory is None:
            raise ValueError("close_memory_on_stop=True requires a memory store")

        self.config = config
        self.workspace_module = workspace_module
        self.cursor_module = cursor_module
        self.logger = logger or configure_logging(config.logging.level, json_output=config.logging.json)
        self.memory = memory
        self.acp_engine = acp
        self.stt_backend = stt_backend
        self.tts_backend = tts_backend
        self.vad_backend = vad_backend
        self.avatar_service = (
            AvatarService(avatar_backend, mapper=avatar_mapper, smoother=avatar_smoother)
            if avatar_backend is not None else None
        )
        self.vision_service = (
            VisionService(vision_backend, image_loader=PillowImageLoader(vision_image_config))
            if vision_backend is not None else None
        )
        self.workspace_perception_bridge = None
        if workspace_perception:
            assert workspace_module is not None and self.vision_service is not None
            self.workspace_perception_bridge = WorkspacePerceptionBridge(
                workspace_module,
                self.vision_service,
                cursor_module=cursor_module,
                signal_rules=workspace_signal_rules,
                profiles=workspace_profiles,
                episode_manager=workspace_episode_manager,
                allow_custom_backend=workspace_allow_custom_vision,
            )
        self._turn_controller = TurnController()
        self.speech_pipeline = (
            SpeechPipeline(self, speech_pipeline_config)
            if vad_backend is not None and stt_backend is not None and tts_backend is not None and llm_backend is not None
            else None
        )
        self.llm_service = (
            LLMService(
                llm_backend,
                timeout_seconds=config.llm.timeout_seconds,
                max_output_bytes=config.llm.max_response_bytes,
            )
            if llm_backend is not None else None
        )
        persistence = EncryptedMemoryAffectPersistence(memory) if persist_efes and memory is not None else None
        self.efes_engine = AffectEngine(persistence=persistence)
        self.chat_engine = (
            ChatEngine(
                self.llm_service,
                memory=memory,
                settings=chat_settings,
                affect_provider=lambda: self.efes_engine.snapshot.vector,
            )
            if self.llm_service is not None else None
        )
        self.identity_engine = IdentityEngine(memory, policy=identity_policy) if memory is not None else None
        self._close_memory_on_stop = close_memory_on_stop
        self._persist_efes = persist_efes
        if audit_log is None and config.security.audit_required:
            audit_log = HashChainAuditLog(config.security.audit_log_path)
        self.audit_log = audit_log
        self.host = Host(config, logger=self.logger, audit_log=audit_log)
        self.proposal_inbox = proposal_inbox
        self.efes_state_persistence = efes_state_persistence
        self.efes_integration_enabled = efes_integration
        self.efes_integration_persistence = efes_integration_persistence
        if efes_integration:
            self.host.register_efes_integration(
                state_persistence=efes_integration_persistence,
            )
        if proposal_inbox is not None:
            self.host.register_proposal_inbox(
                proposal_inbox,
                state_persistence=efes_state_persistence,
            )
        self.state = RuntimeState.CREATED
        self._register_contracts()
        self._register_services()

    @classmethod
    def with_local_llm(
        cls,
        config: HEAConfig,
        **kwargs,
    ) -> "HEARuntime":
        """Create a runtime with the configured localhost-only llama.cpp backend."""
        from hea.llm import LlamaCppBackend, LlamaCppConfig

        if not isinstance(config, HEAConfig):
            raise TypeError("config must be an HEAConfig")
        llm_config = config.llm
        backend = LlamaCppBackend(LlamaCppConfig(
            base_url=llm_config.base_url,
            model=llm_config.model,
            timeout_seconds=llm_config.timeout_seconds,
            max_response_bytes=llm_config.max_response_bytes,
        ))
        return cls(config, llm_backend=backend, **kwargs)

    @classmethod
    def with_local_base_llm(
        cls,
        config: HEAConfig,
        **kwargs,
    ) -> "HEARuntime":
        """Create a runtime for a local base causal LM via llama.cpp /completion.

        This factory is intended for structured HEA controller requests, not
        interactive chat. The LLM endpoint remains restricted to loopback.
        """
        from hea.llm import LlamaCppCompletionBackend, LlamaCppConfig

        if not isinstance(config, HEAConfig):
            raise TypeError("config must be an HEAConfig")
        llm_config = config.llm
        backend = LlamaCppCompletionBackend(LlamaCppConfig(
            base_url=llm_config.base_url,
            model=llm_config.model,
            timeout_seconds=llm_config.timeout_seconds,
            max_response_bytes=llm_config.max_response_bytes,
        ))
        return cls(config, llm_backend=backend, **kwargs)

    @property
    def features(self) -> RuntimeFeatures:
        return RuntimeFeatures(
            llm=self.llm_service is not None,
            chat=self.chat_engine is not None,
            memory=self.memory is not None,
            efes=True,
            efes_persistence=self._persist_efes,
            acp=self.acp_engine is not None,
            identity=self.identity_engine is not None,
            stt=self.stt_backend is not None,
            tts=self.tts_backend is not None,
            vad=self.vad_backend is not None,
            speech_pipeline=self.speech_pipeline is not None,
            avatar=self.avatar_service is not None,
            vision=self.vision_service is not None,
            proposal_inbox=self.proposal_inbox is not None,
            efes_state_persistence=self.efes_state_persistence is not None,
            efes_integration=self.efes_integration_enabled,
            efes_integration_persistence=self.efes_integration_persistence is not None,
            lm=self.workspace_module is not None,
            lrmm=self.cursor_module is not None,
            workspace_perception=self.workspace_perception_bridge is not None,
        )

    def _register_contracts(self) -> None:
        contracts = (
            EventContract(
                "runtime.chat.completed",
                required_fields={"session_id": str, "model": str, "memory_references": int, "latency_ms": int},
                max_payload_bytes=2048,
            ),
            EventContract(
                "runtime.efes.updated",
                required_fields={"event_id": str, "algorithm": str, "vector": dict},
                max_payload_bytes=2048,
            ),
            EventContract(
                "runtime.acp.completed",
                required_fields={"cycle_id": str, "status": str, "steps_used": int, "tokens_reserved": int},
                max_payload_bytes=2048,
            ),
            EventContract(
                "runtime.identity.changed",
                required_fields={"claim_id": str, "operation": str, "status": str, "revision": int},
                max_payload_bytes=2048,
            ),
            EventContract(
                "runtime.speech.transcribed",
                required_fields={"input_bytes": int, "processing_ms": int, "language_hint": str, "model": str, "transcript_bytes": int},
                max_payload_bytes=2048,
            ),
            EventContract(
                "runtime.speech.synthesized",
                required_fields={"output_bytes": int, "duration_ms": int, "sample_rate": int, "channels": int, "model": str},
                max_payload_bytes=2048,
            ),
            EventContract(
                "runtime.vad.completed",
                required_fields={"input_bytes": int, "audio_duration_ms": int, "processing_ms": int, "sample_rate": int, "segment_count": int, "model": str},
                max_payload_bytes=2048,
            ),
            EventContract(
                "runtime.avatar.updated",
                required_fields={"sequence": int, "output_bytes": int, "blend_shape_count": int, "viseme": str, "sha256": str},
                max_payload_bytes=2048,
            ),
            EventContract(
                "runtime.vision.completed",
                required_fields={"input_bytes": int, "width": int, "height": int, "output_chars": int, "processing_ms": int, "model": str},
                max_payload_bytes=2048,
            ),
            EventContract(
                "runtime.speech_pipeline.completed",
                required_fields={"input_bytes": int, "segment_count": int, "processed_turns": int, "skipped_segments": int, "output_files": int, "processing_ms": int},
                max_payload_bytes=2048,
            ),
            EventContract(
                "runtime.turn.changed",
                required_fields={"sequence": int, "from_state": str, "to_state": str, "reason_code": str},
                max_payload_bytes=2048,
            ),
        )
        for contract in contracts:
            self.host.register_event_contract(contract)

    def _register_module(self, module_id: str, *, dependencies: tuple[str, ...] = ()) -> None:
        self.host.register_module(
            ModuleManifest(
                module_id=module_id,
                version="1.5.0",
                dependencies=frozenset(dependencies),
                description=f"HEA v1.5 runtime service: {module_id}",
            ),
            _ReadyModule(module_id),
        )

    def _register_services(self) -> None:
        if self.workspace_module is not None and self.cursor_module is not None:
            register_desktop_modules(self.host, self.workspace_module, self.cursor_module)
        if self.memory is not None:
            self._register_module("runtime.memory")
        if self.llm_service is not None:
            self._register_module("runtime.llm")
        self._register_module(
            "runtime.efes",
            dependencies=("runtime.memory",) if self.features.efes_persistence else (),
        )
        if self.chat_engine is not None:
            dependencies = ["runtime.llm"]
            if self.memory is not None:
                dependencies.append("runtime.memory")
            self._register_module("runtime.chat", dependencies=tuple(dependencies))
        if self.identity_engine is not None:
            self._register_module("runtime.identity", dependencies=("runtime.memory",))
        if self.acp_engine is not None:
            self._register_module("runtime.acp")
        if self.stt_backend is not None:
            self._register_module("runtime.stt")
        if self.tts_backend is not None:
            self._register_module("runtime.tts")
        if self.vad_backend is not None:
            self._register_module("runtime.vad")
        self._register_module("runtime.turn")
        if self.avatar_service is not None:
            self._register_module("runtime.avatar", dependencies=("runtime.efes",))
        if self.vision_service is not None:
            self._register_module("runtime.vision")
        if self.speech_pipeline is not None:
            self._register_module(
                "runtime.speech_pipeline",
                dependencies=("runtime.vad", "runtime.stt", "runtime.tts", "runtime.chat", "runtime.turn"),
            )

    async def start(self) -> None:
        if self.state is RuntimeState.RUNNING:
            return
        if self.state is not RuntimeState.CREATED:
            raise RuntimeErrorHEA(f"Runtime cannot start from state {self.state.value}")
        try:
            await self.host.start()
            self.state = RuntimeState.RUNNING
        except Exception:
            self.state = RuntimeState.FAILED
            raise

    async def stop(self) -> None:
        if self.state is RuntimeState.STOPPED:
            return
        if self.state is RuntimeState.CREATED:
            await self.host.execution_boundary.close()
            self.state = RuntimeState.STOPPED
            if self._close_memory_on_stop and self.memory is not None:
                self.memory.close()
            return
        try:
            if self.host.state in {HostState.RUNNING, HostState.FAILED}:
                await self.host.stop()
        finally:
            if self._close_memory_on_stop and self.memory is not None:
                self.memory.close()
            self.state = RuntimeState.STOPPED if self.host.state is HostState.STOPPED else RuntimeState.FAILED

    def health(self) -> dict[str, object]:
        host_health = self.host.health()
        feature_map = {
            "llm": self.features.llm,
            "chat": self.features.chat,
            "memory": self.features.memory,
            "efes": self.features.efes,
            "efes_persistence": self.features.efes_persistence,
            "acp": self.features.acp,
            "identity": self.features.identity,
            "stt": self.features.stt,
            "tts": self.features.tts,
            "vad": self.features.vad,
            "speech_pipeline": self.features.speech_pipeline,
            "avatar": self.features.avatar,
            "vision": self.features.vision,
            "proposal_inbox": self.features.proposal_inbox,
            "efes_state_persistence": self.features.efes_state_persistence,
            "efes_integration": self.features.efes_integration,
            "efes_integration_persistence": self.features.efes_integration_persistence,
        }
        return {**host_health, "features": feature_map, "runtime_state": self.state.value}

    def new_chat_session(self) -> ChatSession:
        self._require_running()
        if self.chat_engine is None:
            raise RuntimeErrorHEA("Text chat is unavailable: no LLM backend was configured")
        return self.chat_engine.new_session()

    def set_efes_chat_style(self, enabled: bool) -> None:
        """Toggle EFES presentation modulation for chat; never affects authorization."""
        if self.chat_engine is None:
            raise RuntimeErrorHEA("Text chat is unavailable: no LLM backend was configured")
        self.chat_engine.set_efes_style_enabled(enabled)

    async def send_text(self, session: ChatSession, text: str, *, use_memory: bool = False) -> ChatReply:
        self._require_running()
        if self.chat_engine is None:
            raise RuntimeErrorHEA("Text chat is unavailable: no LLM backend was configured")
        reply = await self.chat_engine.send(session, text, use_memory=use_memory)
        await self._emit(Event.create(
            "runtime.chat.completed",
            {
                "session_id": session.session_id,
                "model": reply.model,
                "memory_references": len(reply.memory_record_ids),
                "latency_ms": int(round(reply.latency_seconds * 1000)),
            },
            producer="runtime.chat",
        ))
        return reply

    async def update_affect(self, appraisal: AppraisalInput, *, elapsed_seconds: float = 1.0) -> AffectSnapshot:
        self._require_running()
        snapshot = self.efes_engine.update(appraisal, elapsed_seconds=elapsed_seconds)
        await self._emit(Event.create(
            "runtime.efes.updated",
            {
                "event_id": appraisal.event_id,
                "algorithm": snapshot.algorithm_version,
                "vector": snapshot.vector.to_dict(),
            },
            producer="runtime.efes",
        ))
        return snapshot

    async def decay_affect(self, *, elapsed_seconds: float) -> AffectSnapshot:
        self._require_running()
        snapshot = self.efes_engine.decay(elapsed_seconds=elapsed_seconds)
        await self._emit(Event.create(
            "runtime.efes.updated",
            {
                "event_id": snapshot.source_event_id,
                "algorithm": snapshot.algorithm_version,
                "vector": snapshot.vector.to_dict(),
            },
            producer="runtime.efes",
        ))
        return snapshot

    async def submit_affective_representation(self, state: AffectiveRepresentation):
        self._require_running()
        if not self.features.efes_integration:
            raise RuntimeErrorHEA("EFES I5-I7 Host integration is not configured")
        return await self.host.submit_efes_representation(state)

    async def submit_regulation_result(self, state: RegulationRunResult):
        self._require_running()
        if not self.features.efes_integration:
            raise RuntimeErrorHEA("EFES I5-I7 Host integration is not configured")
        return await self.host.submit_efes_regulation_result(state)

    async def submit_operational_needs(self, state: OperationalNeedRunResult):
        self._require_running()
        if not self.features.efes_integration:
            raise RuntimeErrorHEA("EFES I5-I7 Host integration is not configured")
        return await self.host.submit_efes_operational_needs(state)

    def get_efes_integration_state(self, kind: EFESIntegrationKind):
        self._require_running()
        if not self.features.efes_integration:
            raise RuntimeErrorHEA("EFES I5-I7 Host integration is not configured")
        return self.host.get_efes_integration_state(kind)

    def register_execution_handler(self, action: str, handler) -> None:
        """Register trusted application code before runtime startup."""
        if self.state is not RuntimeState.CREATED:
            raise RuntimeErrorHEA("Execution handlers must be registered before runtime startup")
        self.host.register_execution_handler(action, handler)

    def approve_execution_request(
        self,
        request: ExecutionRequest,
        *,
        approver_id: str,
        human_confirmed: bool,
        ttl_seconds: float = 60.0,
    ) -> ExecutionApprovalCredential:
        self._require_running()
        return self.host.approve_execution_request(
            request,
            approver_id=approver_id,
            human_confirmed=human_confirmed,
            ttl_seconds=ttl_seconds,
        )

    async def execute_approved_request(
        self,
        request: ExecutionRequest,
        credential: ExecutionApprovalCredential,
    ):
        self._require_running()
        return await self.host.execute_approved_request(request, credential)

    def revoke_execution_approval(
        self, credential: ExecutionApprovalCredential
    ) -> bool:
        return self.host.revoke_execution_approval(credential)

    def grant_proposal_reviewer(
        self, reviewer_id: str, *, ttl_seconds: float = 3600
    ) -> ProposalReviewerCredential:
        if self.proposal_inbox is None:
            raise RuntimeErrorHEA("EFES proposal inbox is not configured")
        return self.host.grant_efes_proposal_reviewer(
            reviewer_id, ttl_seconds=ttl_seconds
        )

    def revoke_proposal_reviewer(self, credential: ProposalReviewerCredential) -> bool:
        if self.proposal_inbox is None:
            raise RuntimeErrorHEA("EFES proposal inbox is not configured")
        return self.host.revoke_efes_proposal_reviewer(credential)

    async def submit_proposals(self, result: ArbitrationResult):
        self._require_running()
        return await self.host.submit_efes_proposals(result)

    def list_proposals(
        self, *, status: ProposalReviewStatus | None = None
    ):
        self._require_running()
        return self.host.list_efes_proposals(status=status)

    async def review_proposal(
        self,
        tendency_id: str,
        *,
        credential: ProposalReviewerCredential,
        status: ProposalReviewStatus,
    ):
        self._require_running()
        return await self.host.review_efes_proposal(
            tendency_id,
            credential=credential,
            status=status,
        )

    async def refresh_proposals(self) -> tuple[str, ...]:
        self._require_running()
        return await self.host.refresh_efes_proposals()

    async def run_acp_cycle(self, candidates: tuple[Candidate, ...] | list[Candidate]) -> CycleReport:
        self._require_running()
        if self.acp_engine is None:
            raise RuntimeErrorHEA("ACP is unavailable: no explicitly configured ACPEngine was supplied")
        report = await self.acp_engine.run_cycle(candidates)
        await self._emit(Event.create(
            "runtime.acp.completed",
            {
                "cycle_id": report.cycle_id,
                "status": report.status.value,
                "steps_used": report.steps_used,
                "tokens_reserved": report.tokens_reserved,
            },
            producer="runtime.acp",
        ))
        return report

    async def submit_identity(self, proposal: IdentityProposal) -> tuple[IdentityClaim, IdentityAssessment]:
        self._require_running()
        if self.identity_engine is None:
            raise RuntimeErrorHEA("Identity is unavailable: no encrypted memory store was configured")
        claim, assessment = self.identity_engine.submit(proposal)
        await self._publish_identity_event(claim, "submit")
        return claim, assessment

    async def revise_identity(self, claim_id: str, proposal: IdentityProposal) -> tuple[IdentityClaim, IdentityAssessment]:
        self._require_running()
        if self.identity_engine is None:
            raise RuntimeErrorHEA("Identity is unavailable: no encrypted memory store was configured")
        claim, assessment = self.identity_engine.revise(claim_id, proposal)
        await self._publish_identity_event(claim, "revise")
        return claim, assessment

    async def retire_identity(self, claim_id: str) -> IdentityClaim:
        self._require_running()
        if self.identity_engine is None:
            raise RuntimeErrorHEA("Identity is unavailable: no encrypted memory store was configured")
        claim = self.identity_engine.retire(claim_id)
        await self._publish_identity_event(claim, "retire")
        return claim

    async def transcribe_audio(self, audio_path: str | Path) -> Transcript:
        """Transcribe a caller-supplied local audio file; never opens a microphone."""
        self._require_running()
        if self.stt_backend is None:
            raise RuntimeErrorHEA("STT is unavailable: no speech-to-text backend was configured")
        result = await self.stt_backend.transcribe(audio_path)
        if not isinstance(result, Transcript):
            raise RuntimeErrorHEA("STT backend returned an invalid Transcript result")
        await self._emit(Event.create(
            "runtime.speech.transcribed",
            {
                "input_bytes": result.input_bytes,
                "processing_ms": int(round(result.processing_seconds * 1000)),
                "language_hint": result.language_hint,
                "model": result.model,
                "transcript_bytes": len(result.text.encode("utf-8")),
            },
            producer="runtime.stt",
        ))
        return result

    async def synthesize_speech(self, text: str, output_path: str | Path) -> SpeechArtifact:
        """Write TTS output to a caller-selected WAV path; never plays it."""
        self._require_running()
        if self.tts_backend is None:
            raise RuntimeErrorHEA("TTS is unavailable: no text-to-speech backend was configured")
        result = await self.tts_backend.synthesize(text, output_path)
        if not isinstance(result, SpeechArtifact):
            raise RuntimeErrorHEA("TTS backend returned an invalid SpeechArtifact result")
        await self._emit(Event.create(
            "runtime.speech.synthesized",
            {
                "output_bytes": result.size_bytes,
                "duration_ms": int(round(result.duration_seconds * 1000)),
                "sample_rate": result.sample_rate,
                "channels": result.channels,
                "model": result.model,
            },
            producer="runtime.tts",
        ))
        return result

    async def detect_speech(self, audio_path: str | Path) -> VADResult:
        """Detect speech intervals in a caller-supplied WAV file; never opens a microphone."""
        self._require_running()
        if self.vad_backend is None:
            raise RuntimeErrorHEA("VAD is unavailable: no voice-activity backend was configured")
        result = await self.vad_backend.detect(audio_path)
        if not isinstance(result, VADResult):
            raise RuntimeErrorHEA("VAD backend returned an invalid VADResult")
        await self._emit(Event.create(
            "runtime.vad.completed",
            {
                "input_bytes": result.input_bytes,
                "audio_duration_ms": int(round(result.audio_duration_seconds * 1000)),
                "processing_ms": int(round(result.processing_seconds * 1000)),
                "sample_rate": result.sample_rate,
                "segment_count": len(result.intervals),
                "model": result.model,
            },
            producer="runtime.vad",
        ))
        return result

    @property
    def turn_state(self) -> TurnState:
        return self._turn_controller.state

    @property
    def output_cancel_required(self) -> bool:
        return self._turn_controller.output_cancel_required

    async def evaluate_workspace(
        self, area_id: str, *, include_cursor: bool = False
    ) -> WorkspacePerceptionResult:
        """Evaluate one explicitly requested workspace frame through vision and EFES."""
        self._require_running()
        if self.workspace_perception_bridge is None:
            raise RuntimeErrorHEA("Workspace perception is unavailable")
        return await self.workspace_perception_bridge.capture_and_evaluate(
            area_id, include_cursor=include_cursor
        )

    async def analyze_image_file(self, image_path: str | Path, prompt: str | None = None) -> VisionResult:
        """Analyze one explicitly supplied local image; result remains untrusted and is not persisted."""
        self._require_running()
        if self.vision_service is None:
            raise RuntimeErrorHEA("Vision is unavailable: no local VisionBackend was configured")
        result = await self.vision_service.analyze_file(image_path, prompt)
        await self._emit(Event.create(
            "runtime.vision.completed",
            {
                "input_bytes": result.input_bytes,
                "width": result.width,
                "height": result.height,
                "output_chars": len(result.text),
                "processing_ms": int(round(result.processing_seconds * 1000)),
                "model": result.model,
            },
            producer="runtime.vision",
        ))
        return result

    async def apply_avatar_state(
        self, snapshot: AffectSnapshot, *, elapsed_seconds: float = 0.1, viseme: Viseme = Viseme.REST
    ) -> AvatarRenderReceipt:
        """Map numerical EFES state to a local JSON avatar snapshot; does not render or play audio."""
        self._require_running()
        if self.avatar_service is None:
            raise RuntimeErrorHEA("Avatar bridge is unavailable: no AvatarBackend was configured")
        frame, receipt = await self.avatar_service.apply(
            snapshot, elapsed_seconds=elapsed_seconds, viseme=viseme
        )
        await self._emit(Event.create(
            "runtime.avatar.updated",
            {
                "sequence": frame.sequence,
                "output_bytes": receipt.size_bytes,
                "blend_shape_count": len(frame.blend_shapes) + len(viseme_blend_shapes(viseme)),
                "viseme": viseme.value,
                "sha256": receipt.sha256,
            },
            producer="runtime.avatar",
        ))
        return receipt

    async def process_voice_file(
        self, session: ChatSession, audio_path: str | Path, output_directory: str | Path, *, use_memory: bool = False
    ) -> SpeechPipelineReport:
        """Run VAD → STT → text chat → TTS on a caller-supplied WAV file. No playback occurs."""
        self._require_running()
        if self.speech_pipeline is None:
            raise RuntimeErrorHEA("Speech pipeline is unavailable: configure VAD, STT, TTS and an LLM-backed chat")
        report = await self.speech_pipeline.process_file(
            session, audio_path, output_directory, use_memory=use_memory
        )
        await self._emit(Event.create(
            "runtime.speech_pipeline.completed",
            {
                "input_bytes": report.input_bytes,
                "segment_count": report.segments_detected,
                "processed_turns": len(report.processed_turns),
                "skipped_segments": report.skipped_segments,
                "output_files": len(report.output_files),
                "processing_ms": int(round(report.processing_seconds * 1000)),
            },
            producer="runtime.speech_pipeline",
        ))
        return report

    async def transition_turn(self, target: TurnState, reason: TurnReason) -> TurnTransition:
        """Apply one legal turn transition and publish metadata-only state change."""
        self._require_running()
        transition = self._turn_controller.transition(target, reason)
        await self._emit(Event.create(
            "runtime.turn.changed",
            {
                "sequence": transition.sequence,
                "from_state": transition.previous.value,
                "to_state": transition.current.value,
                "reason_code": transition.reason.value,
            },
            producer="runtime.turn",
        ))
        return transition

    async def _publish_identity_event(self, claim: IdentityClaim, operation: str) -> None:
        # Identity events contain metadata only, never claim text or evidence content.
        await self._emit(Event.create(
            "runtime.identity.changed",
            {
                "claim_id": claim.claim_id,
                "operation": operation,
                "status": claim.status.value,
                "revision": claim.revision,
            },
            producer="runtime.identity",
        ))

    async def _emit(self, event: Event) -> None:
        try:
            await self.host.event_bus.publish(event)
        except EventBusError as exc:
            # Events are notifications after the underlying operation has committed.
            # A slow/closed subscriber must not make callers retry a completed write.
            self.logger.warning(
                "Runtime notification was not delivered",
                extra={"event_type": event.event_type, "state": type(exc).__name__},
            )

    def _require_running(self) -> None:
        if self.state is not RuntimeState.RUNNING or self.host.state is not HostState.RUNNING:
            raise RuntimeErrorHEA("Runtime must be RUNNING before invoking services")
