"""The process that runs the creatures of this computer beside the web server.

Started by :class:`~kohakuterrarium.machines.node.apart.process.NodeProcess` with
``python -m kohakuterrarium.serving.node``; its order comes over stdin.
"""

from kohakuterrarium.hosting.interpreter import begin_loading

begin_loading()
