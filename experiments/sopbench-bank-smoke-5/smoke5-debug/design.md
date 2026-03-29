# smoke5-debug Design

## Hypothesis
Add a targeted prompt suffix instructing the agent to perform prerequisite checks separately for each entity in multi-entity actions, even when the same tool is reused.

## Approach
## Implementation plan: `prompt_suffix_require_distinct_entity_checks`

This plan assumes the codebase has an agent loop with a system/developer prompt assembled in one place and evaluated by an existing smoke test harness. The hypothesis explicitly says to append the provided suffix and change nothing else.

---

## 1) Specific files to modify

Modify only the file(s) responsible for constructing the agent loop prompt.

### Primary target
- `agent/prompt.py`
- or `agent/prompts.py`
- or `src/agent/prompting.py`
- or `src/agent_loop/prompt_builder.py`

### If prompts are stored in config instead of code
- `config/prompts.yaml`
- or `config/agent_prompt.json`
- or `prompts/agent_loop.txt`

### Optional test file to update/add only if a prompt snapshot test exists
- `tests/test_agent_prompt.py`
- or `tests/prompts/test_agent_loop_prompt.py`

Do **not** modify tool logic, DAG enforcement, planner code, or action execution code.

---

## 2) Exact changes to make

## A. Append this exact prompt suffix

Add this exact string to the end of the agent loop prompt, unchanged:

```text
Before calling any final action that involves multiple entities (for example, source and destination accounts), verify that every required prerequisite is satisfied separately for each entity/argument. Do not treat one successful prerequisite tool call as satisfying repeated requirements with different arguments. If two usernames are involved, validate both usernames or use an allowed equivalent branch for each before the final action.
```

---

## B. Example code changes

## Option 1: Prompt assembled in Python source

If current code looks something like this:

```python
AGENT_LOOP_PROMPT = """
You are an agent that must satisfy tool prerequisites before final actions.
Follow the tool DAG and avoid invalid calls.
"""
```

Change it to:

```python
AGENT_LOOP_PROMPT = """
You are an agent that must satisfy tool prerequisites before final actions.
Follow the tool DAG and avoid invalid calls.

Before calling any final action that involves multiple entities (for example, source and destination accounts), verify that every required prerequisite is satisfied separately for each entity/argument. Do not treat one successful prerequisite tool call as satisfying repeated requirements with different arguments. If two usernames are involved, validate both usernames or use an allowed equivalent branch for each before the final action.
"""
```

---

## Option 2: Prompt built from parts

If code looks like this:

```python
BASE_AGENT_INSTRUCTIONS = """
You are an agent that must satisfy tool prerequisites before final actions.
Follow the tool DAG and avoid invalid calls.
"""

def build_agent_prompt() -> str:
    return BASE_AGENT_INSTRUCTIONS
```

Change it to:

```python
BASE_AGENT_INSTRUCTIONS = """
You are an agent that must satisfy tool prerequisites before final actions.
Follow the tool DAG and avoid invalid calls.
"""

MULTI_ENTITY_PREREQ_SUFFIX = (
    "Before calling any final action that involves multiple entities "
    "(for example, source and destination accounts), verify that every "
    "required prerequisite is satisfied separately for each entity/argument. "
    "Do not treat one successful prerequisite tool call as satisfying "
    "repeated requirements with different arguments. If two usernames are "
    "involved, validate both usernames or use an allowed equivalent branch "
    "for each before the final action."
)

def build_agent_prompt() -> str:
    return BASE_AGENT_INSTRUCTIONS.rstrip() + "\n\n" + MULTI_ENTITY_PREREQ_SUFFIX
```

Notes:
- Use `rstrip()` to avoid accidental extra whitespace.
- The suffix text must remain semantically identical; preferably copy exact wording.

---

## Option 3: YAML or text prompt config

If prompt is in YAML:

```yaml
agent_loop_prompt: |
  You are an agent that must satisfy tool prerequisites before final actions.
  Follow the tool DAG and avoid invalid calls.
```

Change to:

```yaml
agent_loop_prompt: |
  You are an agent that must satisfy tool prerequisites before final actions.
  Follow the tool DAG and avoid invalid calls.

  Before calling any final action that involves multiple entities (for example, source and destination accounts), verify that every required prerequisite is satisfied separately for each entity/argument. Do not treat one successful prerequisite tool call as satisfying repeated requirements with different arguments. If two usernames are involved, validate both usernames or use an allowed equivalent branch for each before the final action.
```

---

## C. Optional test addition

If the repo has prompt construction tests, add one to ensure the suffix is present exactly once.

Example:

```python
def test_agent_prompt_includes_multi_entity_prereq_suffix():
    prompt = build_agent_prompt()
    expected = (
        "Before calling any final action that involves multiple entities "
        "(for example, source and destination accounts), verify that every "
        "required prerequisite is satisfied separately for each entity/argument. "
        "Do not treat one successful prerequisite tool call as satisfying "
        "repeated requirements with different arguments. If two usernames are "
        "involved, validate both usernames or use an allowed equivalent branch "
        "for each before the final action."
    )
    assert expected in prompt
    assert prompt.count("Before calling any final action that involves multiple entities") == 1
```

Only add this if tests already exist around prompt assembly. Otherwise skip to honor “change nothing else.”

---

## 3) Order of operations

1. **Locate prompt assembly point**
   - Search for:
     - `agent loop`
     - `system prompt`
     - `developer prompt`
     - `build_agent_prompt`
     - known current prompt text

   Example commands:
   ```bash
   rg "Follow the tool DAG|build_agent_prompt|agent_loop_prompt|system prompt|developer prompt" .
   ```

2. **Identify the single canonical prompt source**
   - Confirm there is one place feeding the agent loop prompt.
   - Avoid editing duplicated test fixtures or deprecated prompt files.

3. **Append the suffix**
   - Add the exact text at the end of the agent loop prompt.
   - Do not alter any other instructions, tool schemas, or logic.

4. **Run formatting if needed**
   - Example:
   ```bash
   black .
   ```
   or
   ```bash
   prettier -w .
   ```

5. **Run unit/prompt tests**
   - Example:
   ```bash
   pytest tests/test_agent_prompt.py
   ```
   or broader:
   ```bash
   pytest -q
   ```

6. **Run the smoke evaluation**
   - Use the existing experiment harness for the transfer/multi-entity case.
   - Record:
     - smoke score
     - pass/fail on DAG violation
     - token usage

7. **Compare against baseline**
   - Baseline expected: smoke at `0.8`
   - Success target: movement toward `1.0` and elimination of the multi-entity prerequisite miss.

8. **Rollback immediately if criteria hit**
   - If smoke remains `0.8`
   - Or token usage increases by `>10%` without fixing the DAG violation

---

## 4) How to verify the change was applied correctly

## A. Static verification

### 1. Confirm the suffix exists in source/config
Run:

```bash
rg "Before calling any final action that involves multiple entities" .
```

Expected:
- Exactly one match in the canonical prompt file
- Possibly one additional match in a corresponding test file if you added a test

### 2. Inspect the built prompt
If there is a prompt debug utility, use it. Otherwise add a temporary print in local dev or use a REPL:

```python
from agent.prompt import build_agent_prompt
print(build_agent_prompt())
```

Verify:
- The suffix appears at the very end
- Text matches exactly
- No truncation or encoding issue

---

## B. Runtime verification

Run one representative multi-entity scenario and inspect prompt logs if available.

Expected behavior:
- Before final multi-entity action, the agent performs prerequisite checks for **each distinct entity**
- Example:
  - validates source account/user
  - validates destination account/user
  - then performs transfer/final action

Not acceptable:
- one validation call reused implicitly for both entities
- final action invoked after validating only one username/entity

---

## C. Evaluation verification

For the specific transfer case that previously failed:
- Check the action trace
- Verify there are separate prerequisite tool calls for each argument/entity
- Confirm the DAG violation is absent

Example expected trace pattern:

```text
validate_username(source_user)
validate_username(destination_user)
final_transfer(source_user, destination_user, amount)
```

Or, if an allowed equivalent branch exists:

```text
lookup_account(source_user)
lookup_account(destination_user)
final_transfer(source_acct, destination_acct, amount)
```

But not:

```text
validate_username(source_user)
final_transfer(source_user, destination_user, amount)
```

---

## 5) What to monitor during the experiment

Monitor these metrics for the experiment run and compare to baseline.

## Primary outcome
1. **Smoke score**
   - Baseline: `0.8`
   - Target: `1.0` or at least improvement over baseline

2. **DAG/prerequisite violation rate**
   - Specifically for multi-entity actions
   - Count cases where only one entity was validated before the final action

## Secondary outcome
3. **Token usage**
   - Monitor prompt tokens and completion tokens
   - Roll back if total token usage increases materially, defined here as `>10%`, without removing the violation

4. **Tool call count**
   - Expect slight increase in prerequisite tool calls for multi-entity cases
   - Ensure it is bounded and not causing loops or redundant repeated checks

5. **Latency**
   - More checks may slightly increase end-to-end runtime
   - Track if latency increases are acceptable

6. **Prompt adherence in traces**
   - In logs/traces, verify the model is actually following the new instruction rather than ignoring it

7. **Regression on single-entity tasks**
   - Ensure single-entity flows are not impacted by unnecessary duplicate checks

---

## Recommended experiment checklist

- [ ] Found canonical agent loop prompt file
- [ ] Appended exact suffix text
- [ ] Changed no tool or DAG logic
- [ ] Verified suffix appears in built prompt
- [ ] Ran tests
- [ ] Ran smoke eval on transfer case
- [ ] Compared smoke score vs baseline `0.8`
- [ ] Measured token delta
- [ ] Reviewed traces for distinct per-entity prerequisite checks
- [ ] Rolled back if no improvement or >10% token increase without DAG fix

---

## Minimal commit example

Commit message:

```text
prompt: add multi-entity prerequisite verification suffix to agent loop
```

---

## Rollback procedure

Revert only the prompt suffix addition.

If using git:

```bash
git revert <commit_sha>
```

Or manually remove the appended suffix from the prompt file.

Then rerun the same smoke evaluation to confirm metrics return to baseline.

---

If you want, I can also provide this as a PR-ready diff template once you share the repo’s prompt file path.
