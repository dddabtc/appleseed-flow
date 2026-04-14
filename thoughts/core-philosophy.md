# Appleseed Flow — Core Philosophy

1. 流程顺序代码控制，不让 LLM 决定下一步
2. 能调 API 的不让 LLM 编
3. 能用枚举约束的不让 LLM 自由发挥
4. 每步输出必须过验证，不通过就重试

---

In English:

1. Flow order is code-controlled — LLM never decides "what's next"
2. If an API can fetch it, don't let the LLM generate it
3. If an enum can constrain it, don't let the LLM freestyle
4. Every step output must pass validation — retry on failure
