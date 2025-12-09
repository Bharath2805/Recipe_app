# RecipeAppp Crew

Welcome to the RecipeAppp Crew project, powered by [crewAI](https://crewai.com). This template is designed to help you set up a multi-agent AI system with ease, leveraging the powerful and flexible framework provided by crewAI. Our goal is to enable your agents to collaborate effectively on complex tasks, maximizing their collective intelligence and capabilities.

## Installation

Ensure you have Python >=3.10 <3.14 installed on your system. This project uses [UV](https://docs.astral.sh/uv/) for dependency management and package handling, offering a seamless setup and execution experience.

First, if you haven't already, install uv:

```bash
pip install uv
```

Next, navigate to your project directory and install the dependencies:

(Optional) Lock the dependencies and install them by using the CLI command:
```bash
crewai install
```
### Customizing

**Add your `OPENAI_API_KEY` into the `.env` file**

- Modify `src/recipe_appp/config/agents.yaml` to define your agents
- Modify `src/recipe_appp/config/tasks.yaml` to define your tasks
- Modify `src/recipe_appp/crew.py` to add your own logic, tools and specific args
- Modify `src/recipe_appp/main.py` to add custom inputs for your agents and tasks

## Running the Project

To kickstart your crew of AI agents and begin task execution, run this from the root folder of your project:

```bash
$ crewai run
```

This command initializes the recipe_appp Crew, assembling the agents and assigning them tasks as defined in your configuration.

This example, unmodified, will run the create a `report.md` file with the output of a research on LLMs in the root folder.

## Understanding Your Crew

The recipe_appp Crew is composed of multiple AI agents, each with unique roles, goals, and tools. These agents collaborate on a series of tasks, defined in `config/tasks.yaml`, leveraging their collective skills to achieve complex objectives. The `config/agents.yaml` file outlines the capabilities and configurations of each agent in your crew.

## Support

For support, questions, or feedback regarding the RecipeAppp Crew or crewAI.
- Visit our [documentation](https://docs.crewai.com)
- Reach out to us through our [GitHub repository](https://github.com/joaomdmoura/crewai)
- [Join our Discord](https://discord.com/invite/X4JWnZnxPb)
- [Chat with our docs](https://chatg.pt/DWjSBZn)

Let's create wonders together with the power and simplicity of crewAI.


Here’s your **complete `README.md`** with everything we discussed, formatted cleanly for GitHub:

---

# 🍲 NutriWell Kitchen – AI Recipe Generator

AI-powered recipe generator with nutrition insights, built using **CrewAI** and **Streamlit**.
Generates custom recipes based on your preferences and available ingredients.

---

## 📦 Prerequisites

* **Python 3.12** (recommended)
  ❌ Avoid Python 3.13 — some dependencies like `tiktoken` fail to build.
* **pip** (comes with Python)
* **Serper API Key** – [Get one here](https://serper.dev)
* **OpenAI API Key** – [Get one here](https://platform.openai.com)

---

## 🚀 Setup Guide

### 1️⃣ Clone the Repository

```bash
git clone https://github.com/yourusername/your-repo-name.git
cd your-repo-name
```

---

### 2️⃣ Create & Activate a Virtual Environment

```bash
# Create venv with Python 3.12
python3.12 -m venv .venv

# Activate (Mac/Linux)
source .venv/bin/activate

# Activate (Windows PowerShell)
.venv\Scripts\Activate
```

---

### 3️⃣ Install Dependencies

```bash
pip install --upgrade pip
pip install -r requirements.txt
```

---

### 4️⃣ Set Environment Variables

Create a file named `.env` in the project root:

```env
OPENAI_API_KEY=your_openai_api_key_here
SERPER_API_KEY=your_serper_api_key_here
```

---

### 5️⃣ Run the Application

```bash
python -m streamlit run app.py
```

Streamlit will display:

```
Local URL: http://localhost:8501
Network URL: http://<your-ip>:8501
```

Open the **Local URL** in your browser.

---

## 🛠 Useful Commands

```bash
# Deactivate venv
deactivate

# Clear Streamlit cache
streamlit cache clear

# Check Python version
python --version

# Check which Python you’re using
which python
```

---

## 🐞 Troubleshooting

| Issue                                             | Cause                     | Solution                                         |
| ------------------------------------------------- | ------------------------- | ------------------------------------------------ |
| `ImportError: cannot import name 'SerperDevTool'` | Wrong Python environment  | Activate `.venv` and reinstall dependencies      |
| `ModuleNotFoundError`                             | Dependencies missing      | `pip install -r requirements.txt` inside `.venv` |
| `tiktoken` build errors                           | Python 3.13               | Use Python 3.12                                  |
| API key errors                                    | Invalid or missing `.env` | Check `.env` file                                |

---

## 📜 License

MIT License – free to use, modify, and distribute.

---

If you want, I can **also** make a `setup.sh` so all you’d need to do in future is:

```bash
./setup.sh
```

and it will install Python venv, dependencies, and prepare `.env`.

Do you want me to add that script into this README?

