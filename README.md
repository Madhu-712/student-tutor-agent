# Student Tutor Agent

A tutorial repository for building an AI agent that helps students learn any topic using tools.

The agent should adapt explanations to the student's level, break complex ideas into steps, ask formative questions, and use tools to retrieve documentation, run code, search a course library, or create practice exercises.

## What you will build

- A conversational tutoring workflow
- Topic, level, and learning-goal detection
- Tool-using agents that retrieve trusted information
- Step-by-step explanations and guided practice
- Quizzes with feedback and progress tracking
- A simple chat interface for students

## Example learning flow

1. The student chooses a topic and current skill level.
2. The agent creates a short learning plan.
3. It explains one concept at a time.
4. The agent asks a check-for-understanding question.
5. Tools retrieve examples or run code when needed.
6. The student completes a practice problem and receives feedback.
7. The agent revises the plan based on the result.

## Suggested architecture

```text
Student UI
    |
Tutor Agent
    |- Planner: sets the next learning step
    |- Retriever: finds relevant course material
    |- Code Tool: runs examples safely
    |- Quiz Tool: creates and grades practice questions
    |- Memory: tracks preferences and progress
```

## Project structure

```text
student-tutor-agent/
├── README.md
├── src/
│   ├── agent.py
│   ├── tools/
│   └── memory/
├── tests/
├── examples/
└── requirements.txt
```

## Getting started

```bash
git clone https://github.com/Madhu-712/student-tutor-agent.git
cd student-tutor-agent
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python src/agent.py
```

The source files will be added as each tutorial lesson is implemented.

## Tutorial lessons

1. Define the tutor persona and conversation rules.
2. Add structured student profiles and learning goals.
3. Build a retriever for trusted teaching materials.
4. Add a safe code-execution tool.
5. Create explanations and formative questions.
6. Generate quizzes and provide actionable feedback.
7. Track learning progress across sessions.
8. Add a user interface and deployment configuration.

## Example tutor prompt

```text
You are a patient tutor. First identify the student's learning goal and current level.
Use short, clear explanations and examples tailored to that level.
Do not reveal the answer immediately; guide the student with questions.
Use tools only when they help verify facts or demonstrate a concept.
Finish each session with a quick check for understanding.
```

## Safety and quality guidelines

- Use trusted, age-appropriate sources.
- Clearly distinguish teaching material from generated answers.
- Do not collect personal or sensitive student data.
- Add safeguards around code execution and external tools.
- Encourage students to develop their own reasoning.
- Keep an audit trail of tool calls and responses.

## Contributing

Contributions are welcome. Add a lesson, example, test, or improvement with a clear description and reproducible instructions.
