#!/usr/bin/env bash
# 이 서버의 지금 공인 IP 를 DuckDNS 에 알린다 — 인스턴스를 껐다 켜면 IP 가 바뀌어도 주소는 그대로다(docs/deploy.md).
# 값은 .env 의 DUCKDNS_DOMAIN(`.duckdns.org` 앞부분만)·DUCKDNS_TOKEN 에서 읽는다. 첫 인자로 다른 env 파일을 줄 수 있다.
set -eu

env_file="${1:-$(dirname "$0")/../../.env}"
read_env() { grep -m1 "^$1=" "$env_file" 2>/dev/null | cut -d= -f2- | tr -d '[:space:]' || true; }

domain=$(read_env DUCKDNS_DOMAIN)
token=$(read_env DUCKDNS_TOKEN)

if [ -z "$domain" ] || [ -z "$token" ]; then
  echo "DUCKDNS_DOMAIN 과 DUCKDNS_TOKEN 을 $env_file 에 넣으세요" >&2
  exit 1
fi
case "$domain" in
  *[!a-zA-Z0-9-]*)
    echo "DUCKDNS_DOMAIN 에는 .duckdns.org 앞부분만 넣으세요 (영문·숫자·-)" >&2
    exit 1 ;;
esac

# 토큰이 든 주소는 표준 입력으로 넘긴다 — 명령줄에 쓰면 프로세스 목록에 보인다. ip= 를 비우면 DuckDNS 가 요청이 온 IP 를 쓴다
result=$(printf 'url = "https://www.duckdns.org/update?domains=%s&token=%s&ip="\n' "$domain" "$token" \
  | curl -sS --max-time 20 -K -) || result=""

if [ "$result" != "OK" ]; then
  echo "DuckDNS 갱신 실패 — 이름과 토큰, 인터넷 연결을 확인하세요" >&2
  exit 1
fi
echo "DuckDNS 갱신 완료: $domain.duckdns.org"
