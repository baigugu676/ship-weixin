#!/bin/sh
# Neo4j 看门狗：容器 8G 内存下 neo4j 偶发被 OOM 杀掉，这里每 60 秒探一次，掉线就拉起来。
while true; do
  if ! ss -ltn 2>/dev/null | grep -q ':7687'; then
    echo "[$(date '+%F %T')] neo4j 未监听，尝试重启" >> /workspace/29project/neo4j-watchdog.log
    sh /workspace/29project/tools/start-neo4j.sh >> /workspace/29project/neo4j-watchdog.log 2>&1
  fi
  sleep 60
done