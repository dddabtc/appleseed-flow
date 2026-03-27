# R2 design

Added post_llm handling in agent_loop to intercept should_succeed=False outcomes and guard against empty tool arguments before execution. This used the hookable loop introduced in R0.
