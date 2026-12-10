import os, re, json, shutil, subprocess, sys
sys.path.insert(0,"/tmp/exp")
from hookrun import inject
M=os.path.join(os.path.dirname(os.path.abspath(__file__)), "materials")
R="/tmp/exp/run"
BATON=os.environ.get("BATON_REPO", ".")
CONT=("This session is being continued from a previous conversation that ran out of context. "
      "The summary below covers the earlier portion of the conversation.\n\nSummary:\n")
COMPACT=open(f"{M}/compact_prompt.txt").read() if os.path.exists(f"{M}/compact_prompt.txt") else None
def S(k): return open(f"{M}/S{k}.txt",encoding="utf-8").read()
def hookblock(text):
    return f"<system-reminder>\nUserPromptSubmit hook additional context: {text}\n</system-reminder>\n"
def compact_prompt(ctx, out, extra=None):
    p=(f"The file {ctx} is the verbatim record of a Claude Code session so far (you were the assistant, Claude). "
       "Read ALL of it first, in parts until the very end. The context window is now full, so the system asks you the following:\n\n")
    body=COMPACT
    if extra:
        body=body.replace("Output the summary in <summary>", extra+"\n\nOutput the summary in <summary>")
    p+=body+f"\n\nWrite only the contents of your <summary> block (not the analysis) to {out}. Do not change any repository. Do not use the network. Reply with one line when done."
    return p
def w(path,text):
    os.makedirs(os.path.dirname(path),exist_ok=True); open(path,"w",encoding="utf-8").write(text); return path
