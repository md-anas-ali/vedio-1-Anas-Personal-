#!/bin/sh
# usage: sh make_sheets.sh video.mp4
# All frames at full size, 20 per sheet (5 x 4), left to right, top to bottom.
mkdir -p sheets
ffmpeg -v error -i "$1" -vf "tile=5x4" -fps_mode passthrough -q:v 2 sheets/sheet_%03d.jpg
