# RhinoMCP

The language of the bridge between an AI client and Rhino: what a client asks for, what Rhino does with it, and what the client is told afterwards.

## Language

**Session**:
One client process as the plugin knows it, the same across that client's reconnects.
_Avoid_: Connection (a session outlives its connections), client id

**Change**:
A command that alters the Rhino document or the Grasshopper canvas, as opposed to one that only reads.
_Avoid_: Mutation, write, edit

**Last change result**:
The result of the most recent change a session made, whether or not the client received it.
_Avoid_: Pending result, undelivered result, cached response
