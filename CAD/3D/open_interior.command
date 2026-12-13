#!/bin/sh
# Opens the interior design file in Blender (architecture and Poly Haven furniture are linked in).
cd "$(dirname "$0")"
open -a Blender interior.blend
