# Week 3 Submission — Research Desk

## What I built

I upgraded my week 2 research agent into a more better research agent.The old agent forgot everything when the terminal closed. Now the agent saves every conversation as a JSON session inside '.agent/sessions/', so I can make a list of sessions in (list_sessions) and resume a previous research chat using its session ID.
I also added 'AGENTS.md' as procedural memory. This file contains project rules such as citation style, when to use paper tools, when to use web tools, and where to save notes.
Project has four file tools: 'read_file', 'write_file', 'list_files', and 'edit_file'. These tools are sandboxed inside 'WORKSPACE_ROOT', we use 'WORKSPACE_ROOT' so that the model cannot access files outside the project folder. 'read_file' returns line numbers and supports pagination, while 'edit_file' can replace, delete, or append lines and returns a small diff preview.
I also replaced the Week 2 AlphaXiv MCP approach with my own paper tools using the Hugging Face Papers API. The agent can search papers using 'paper_search' and read metadata/markdown using 'read_paper'.
I write the code into an agent class structure. 'Agent' owns the brain: message history, session saving/loading, the model loop, tool dispatch, and the tool registry. 'REPLAgent' only owns terminal input/output. 'TUIAgent' is in 'tui.py' and use the same brain in a Textual interface.


## Why I built

I split the project into separate files because it is easier to debug and read.The main brain code is in 'agent.py' ,file tools in 'tools/files.py',web tools are in 'tools/web.py' ,paper tools are in 'tools/papers.py' , and the TUI in 'tui.py'.
We use sessions ,list_sessions to make research agent more better to remember and load memory.
The sandbox and structured '{ "content": ... }' / '{ "error": ... } 'responses make the tools predictable and safer. We use sandbox so that the agent only read files from the folder and not excess any secret file.


## What I learned

I learned how agents manage memory using files, and save in list. I also learned why tools should be small and predictable, why line numbers help editing, and why the UI should not contain the main agent loop. 


Note : the given "deepseek/deepseek-v4-flash:free" model is not working in my file due to less credits so i use the model "openrouter/free" sorry for that.