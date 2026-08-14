#!/usr/bin/bash

# Cleanup loop - runs forever
while true; do
    find ~/.openclaw/workspace/translator -name "*.md" ! -name "AGENTS.md" ! -name "README.md" -exec rm {} \;
    #find ~/.openclaw/workspace/translator -name "*.md" ! -name "AGENTS.md" -exec rm {} \;
    #find ~/.openclaw/workspace/translator-text -name "*.md" ! -name "AGENTS.md" -exec rm {} \;
    sleep 300  # Wait 5 minutes (300 seconds)
done

