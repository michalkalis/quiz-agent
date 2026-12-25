#!/usr/bin/env zsh
# Wait until no generation stream of the wave is running, then review, rate and merge it. Usage: after_gen.sh <wave> <lang>
RUN=${0:A:h}; W=$1; L=$2
sleep 60
while pgrep -f "run(_n)?\.sh $L $W " > /dev/null; do sleep 30; done
echo "gen finished $W $(date '+%H:%M'): $(ls $RUN/gen | grep -c "^$W-[0-9]*\.json$") files; $(grep -h 'STOP\|QUOTA' $RUN/logs/run-$W-*.log | tail -2)" >> $RUN/logs/review-$W.log
exec $RUN/review_wave.sh $W $L
