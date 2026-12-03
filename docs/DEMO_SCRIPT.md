# Demo video script (target 2:45, rules ask for 2-4 min)

Record your screen (OBS Studio, or Win+Alt+R / Xbox Game Bar on Windows) with the app open at
http://localhost:8501 (or the live URL). Upload to YouTube as **Unlisted** and paste the link in Devpost.
Read naturally; you do not need to read word by word.

---

**0:00-0:20 · Hook (camera or app title on screen)**
"Hi, I'm Casthiel. I spent nineteen years in public education in Brazil, most recently as a school principal.
In every classroom there are students who need the same lesson in a different shape: shorter sentences, smaller
steps, simpler language, or a harder challenge. Teachers do that by hand, every week. Adapta does it with agents,
and proves the result still teaches the same thing."

**0:20-0:45 · Input**
Pick the sample "Photosynthesis". Show the lesson text and the four learner profiles.
"I paste one lesson, choose the learner profiles, and pick a model. Here I'm using [say the provider you chose].
It works with any OpenAI-compatible model, a local model with Ollama, or even fully offline."
Click **Adapt lesson**.

**0:45-1:15 · Agents working (status panel)**
"First the Analyst agent extracts what must never be lost: the objectives, key concepts and vocabulary.
Then one Adapter per profile rewrites the lesson in parallel using Universal Design for Learning strategies.
Each version goes to the Critic. The Critic does not just ask the model; it measures reading level,
sentence length and concept coverage in code. If the version fails, the issues go back to the Adapter."

**1:15-2:00 · Results**
Open the "Reading support" tab. Point at the right column.
"Here is the version for students who need reading support. On the right: the critic score, concept coverage,
the reading grade against the target, and how many rounds it took."
Open "Attention support": "Same lesson, chunked into short steps with checkpoints."
Open "Advanced": "And an enrichment version with a real-world extension question."
If any tab shows "needs teacher review": "When the Critic is not satisfied, it says so and lists the open issues.
The teacher stays in control."

**2:00-2:25 · Engineering**
Open the "Agent trace" tab.
"Every step is traced. Outputs are validated with Pydantic; invalid JSON gets one repair attempt; rate limits
are retried with backoff; and if the provider is down, the agent falls back to a transparent rule-based mode,
marked here with the life-buoy icon, so the teacher never gets an empty screen."
Optional: show `pytest -q` passing in a terminal for 3 seconds.

**2:25-2:45 · Close**
Click **Printable handouts (.docx)**, open the file briefly.
"One click gives printable handouts for each group, in English or Portuguese. Adapta: one lesson in, one version
for every learner out. Thank you."
