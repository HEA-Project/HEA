# Anti-Daemon Protocol

The Anti-Daemon Protocol (or “ADP”) is a protocol designed to protect your PC from the uncontrolled behavior of certain types of HEA.

## What does it do?
It's very simple: if an HEA model starts trying to corrupt system files or folders, or sends dangerous and critical instructions to the system, the protocol imposes a penalty through EFES. This protocol DOES NOT IMPOSE THE PENALTY; it simply opens a protocol terminal (Console-PyDP, built with tkinter). If it detects that the model is starting to do this, it provides instructions to quickly configure the penalty, and you execute the command. (WARNING: CPyDP IS NOT A UNIX-STYLE TERMINAL EMULATOR; IT IS A SIMPLE CONSOLE FOR IMPOSING A PENALTY IN THE EVENT THAT THE MODEL DOES WHAT IS DESCRIBED ABOVE)

