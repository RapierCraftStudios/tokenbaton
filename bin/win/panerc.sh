# Startup file of the shell in a baton pane on Windows (bin/panehost.py). A login shell with Git's own prompt takes over a
# second to come up; this keeps your ~/.bashrc and shows the folder, which baton also reads from the window title.
[ -f ~/.bashrc ] && . ~/.bashrc
PROMPT_COMMAND=
PS1='\[\e]0;MINGW64:$PWD\a\]\[\e[33m\]\w\[\e[0m\]\n$ '
