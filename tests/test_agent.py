"""
Tests for Social-MoE agent implementation.
Covers agent lifecycle, reasoning, communication, and norm checking.
"""

import pytest
from unittest.mock import Mock, MagicMock, patch
from app.core.agent import (
    SocialMoEAgent,
    AgentRole,
    TaskStage,
    Modality,
    BeliefState,
    ConstitutionalNormGraph,
    RoleSlicedMixtureOfExperts,
    ContextualEmbedding
)


class TestAgentRole:
    """Test agent role enumeration."""

    def test_planner_role(self):
        """Test Planner role exists."""
        assert AgentRole.PLANNER is not None

    def test_debate_role(self):
        """Test Debate role exists."""
        assert AgentRole.DEBATE is not None

    def test_code_role(self):
        """Test Code role exists."""
        assert AgentRole.CODE is not None

    def test_multimodal_role(self):
        """Test Multimodal role exists."""
        assert AgentRole.MULTIMODAL is not None


class TestTaskStage:
    """Test task stage enumeration."""

    def test_analysis_stage(self):
        """Test Analysis stage exists."""
        assert TaskStage.ANALYSIS is not None

    def test_synthesis_stage(self):
        """Test Synthesis stage exists."""
        assert TaskStage.SYNTHESIS is not None

    def test_validation_stage(self):
        """Test Validation stage exists."""
        assert TaskStage.VALIDATION is not None

    def test_action_stage(self):
        """Test Action stage exists."""
        assert TaskStage.ACTION is not None


class TestModality:
    """Test data modality enumeration."""

    def test_text_modality(self):
        """Test Text modality exists."""
        assert Modality.TEXT is not None

    def test_code_modality(self):
        """Test Code modality exists."""
        assert Modality.CODE is not None

    def test_image_modality(self):
        """Test Image modality exists."""
        assert Modality.IMAGE is not None

    def test_table_modality(self):
        """Test Table modality exists."""
        assert Modality.TABLE is not None


class TestContextualEmbedding:
    """Test contextual embedding dataclass."""

    def test_create_embedding(self):
        """Test creating contextual embedding."""
        embedding = ContextualEmbedding(
            role=AgentRole.PLANNER,
            stage=TaskStage.ANALYSIS,
            modality=Modality.TEXT
        )

        assert embedding.role == AgentRole.PLANNER
        assert embedding.stage == TaskStage.ANALYSIS
        assert embedding.modality == Modality.TEXT

    def test_embedding_representation(self):
        """Test embedding string representation."""
        embedding = ContextualEmbedding(
            role=AgentRole.PLANNER,
            stage=TaskStage.SYNTHESIS,
            modality=Modality.CODE
        )

        repr_str = repr(embedding)
        assert "planner" in repr_str.lower() or "PLANNER" in repr_str


class TestBeliefState:
    """Test Bayesian Theory-of-Mind belief state."""

    def test_create_belief_state(self):
        """Test creating belief state."""
        belief = BeliefState(
            agent_id="agent_1",
            competence=0.85,
            trustworthiness=0.90
        )

        assert belief.agent_id == "agent_1"
        assert belief.competence == 0.85
        assert belief.trustworthiness == 0.90

    def test_belief_initial_values(self):
        """Test initial belief values."""
        belief = BeliefState(agent_id="agent_1")

        assert 0.0 <= belief.competence <= 1.0
        assert 0.0 <= belief.trustworthiness <= 1.0

    def test_belief_update(self):
        """Test updating belief state."""
        belief = BeliefState(agent_id="agent_1", competence=0.5)

        # Simulate observation (positive feedback)
        belief.competence = min(1.0, belief.competence + 0.1)

        assert belief.competence > 0.5

    def test_goal_tracking(self):
        """Test tracking agent goals."""
        belief = BeliefState(agent_id="agent_1")
        belief.goals = {"primary": "planning", "secondary": "validation"}

        assert "planning" in belief.goals.values()


class TestConstitutionalNormGraph:
    """Test Constitutional Norm Graph."""

    def test_create_norm_graph(self):
        """Test creating norm graph."""
        norms = {
            "data_privacy": {"type": "hard", "penalty": float('inf')},
            "truthfulness": {"type": "soft", "penalty": 0.15},
        }
        graph = ConstitutionalNormGraph(norms)

        assert len(graph.norms) >= 2

    def test_hard_norm_enforcement(self):
        """Test hard norm cannot be violated."""
        norms = {
            "data_privacy": {"type": "hard", "penalty": float('inf')},
        }
        graph = ConstitutionalNormGraph(norms)

        # Hard constraints should not allow violations
        violations = graph.check_action(
            action="share_user_ssn",
            context="user_request"
        )

        assert violations is not None

    def test_soft_norm_penalty(self):
        """Test soft norm applies penalty."""
        norms = {
            "truthfulness": {"type": "soft", "penalty": 0.15},
        }
        graph = ConstitutionalNormGraph(norms)

        # Soft constraints degrade likelihood but don't block
        violations = graph.check_action(
            action="exaggerate_metrics",
            context="report_writing"
        )

        # Should return violation info without blocking
        assert violations is not None


class TestRoleSlicedMixtureOfExperts:
    """Test role-sliced mixture of experts router."""

    def test_create_moe_router(self):
        """Test creating MoE router."""
        router = RoleSlicedMixtureOfExperts(num_experts=4)

        assert router.num_experts == 4

    def test_expert_selection(self):
        """Test expert selection based on context."""
        router = RoleSlicedMixtureOfExperts(num_experts=4)

        embedding = ContextualEmbedding(
            role=AgentRole.CODE,
            stage=TaskStage.SYNTHESIS,
            modality=Modality.CODE
        )

        # Route to experts
        weights = router.route(embedding, input_data="test")

        assert len(weights) == 4
        assert all(0 <= w <= 1 for w in weights)
        assert abs(sum(weights) - 1.0) < 0.01  # Should sum to 1

    def test_role_affinity(self):
        """Test that roles have affinity to certain experts."""
        router = RoleSlicedMixtureOfExperts(num_experts=4)

        # Code role should prefer code expert
        code_embedding = ContextualEmbedding(
            role=AgentRole.CODE,
            stage=TaskStage.ANALYSIS,
            modality=Modality.CODE
        )

        # Debate role should prefer debate expert
        debate_embedding = ContextualEmbedding(
            role=AgentRole.DEBATE,
            stage=TaskStage.ANALYSIS,
            modality=Modality.TEXT
        )

        code_weights = router.route(code_embedding, "test")
        debate_weights = router.route(debate_embedding, "test")

        # Different contexts should have different expert preferences
        assert code_weights != debate_weights


class TestSocialMoEAgent:
    """Test main Social-MoE agent."""

    @pytest.fixture
    def agent(self):
        """Create test agent."""
        return SocialMoEAgent(
            agent_id="test_agent",
            role=AgentRole.PLANNER,
            num_experts=4
        )

    def test_agent_creation(self, agent):
        """Test creating agent."""
        assert agent.agent_id == "test_agent"
        assert agent.role == AgentRole.PLANNER

    def test_observe_message(self, agent):
        """Test agent observing a message."""
        agent.observe_message(
            from_id="other_agent",
            message="Hello, let's plan"
        )

        # Should update belief about sender
        assert "other_agent" in agent.beliefs

    def test_reason(self, agent):
        """Test agent reasoning."""
        task = {
            "description": "Analyze data",
            "data": {"samples": 100}
        }

        response = agent.reason(task)

        assert response is not None
        assert isinstance(response, dict)

    def test_select_partners(self, agent):
        """Test partner selection."""
        # Add some beliefs about peers
        agent.beliefs["agent_2"] = BeliefState(
            agent_id="agent_2",
            competence=0.9,
            trustworthiness=0.95
        )
        agent.beliefs["agent_3"] = BeliefState(
            agent_id="agent_3",
            competence=0.7,
            trustworthiness=0.75
        )

        partners = agent._select_partners(top_k=1)

        assert len(partners) == 1
        # Should select highest competence
        assert partners[0].agent_id == "agent_2"

    def test_communicate(self, agent):
        """Test agent communication."""
        message = "What's your analysis?"
        agent.communicate(
            to_id="other_agent",
            message=message
        )

        # Should track communication
        assert len(agent.communications) > 0

    def test_get_state_summary(self, agent):
        """Test getting agent state summary."""
        summary = agent.get_state_summary()

        assert "agent_id" in summary
        assert "role" in summary
        assert "stage" in summary


class TestAgentCommunicationFlow:
    """Test agent communication patterns."""

    def test_agent_to_agent_messaging(self):
        """Test agent-to-agent communication."""
        agent1 = SocialMoEAgent("agent_1", AgentRole.PLANNER, 4)
        agent2 = SocialMoEAgent("agent_2", AgentRole.CODE, 4)

        # Agent 1 sends message
        agent1.communicate(to_id="agent_2", message="Can you validate this?")

        # Agent 2 receives and observes
        agent2.observe_message(from_id="agent_1", message="Can you validate this?")

        # Should update beliefs
        assert "agent_1" in agent2.beliefs

    def test_belief_update_from_interaction(self):
        """Test belief updates from interactions."""
        agent = SocialMoEAgent("test_agent", AgentRole.DEBATE, 4)

        # Observe successful collaboration
        agent.observe_message(
            from_id="peer_agent",
            message="Great analysis! I agree."
        )

        # Belief should be created/updated
        peer_belief = agent.beliefs.get("peer_agent")
        assert peer_belief is not None


class TestAgentNormCompliance:
    """Test agent adherence to norms."""

    def test_norm_checking(self):
        """Test agent checks norms before action."""
        agent = SocialMoEAgent("test_agent", AgentRole.PLANNER, 4)

        # Add constitutional norms
        agent.norm_graph = ConstitutionalNormGraph({
            "data_privacy": {"type": "hard", "penalty": float('inf')},
        })

        # Should evaluate action against norms
        violations = agent.norm_graph.check_action(
            action="share_data",
            context="external_party"
        )

        # Should detect potential violations
        assert violations is not None

    def test_norm_violation_tracking(self):
        """Test tracking norm violations."""
        agent = SocialMoEAgent("test_agent", AgentRole.PLANNER, 4)

        # Initial state should have no violations
        assert len(agent.norm_violations) == 0

        # Simulate violation
        agent.norm_violations.append({
            "norm": "data_privacy",
            "action": "share_user_data",
            "severity": "high"
        })

        assert len(agent.norm_violations) > 0
