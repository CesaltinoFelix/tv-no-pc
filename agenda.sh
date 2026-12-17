#!/system/bin/sh
D=/data/local/tmp
CONF=$D/agenda.conf
PIDF=$D/agenda.pid

if [ -f $PIDF ] && kill -0 "$(cat $PIDF)" 2>/dev/null; then
  exit 0
fi
echo $$ > $PIDF

acao() {
  case "$1" in
    apagar)
      v=$(cmd media_session volume --stream 3 --get 2>/dev/null | sed -n 's/.*volume is \([0-9]*\) in range.*/\1/p')
      if [ -n "$v" ] && [ "$v" -gt 0 ]; then echo "$v" > $D/vol_antes; fi
      echo "blenable 0" > /proc/msp/panel
      cmd media_session volume --stream 3 --set 0 > /dev/null 2>&1
      ;;
    acender)
      echo "blenable 1" > /proc/msp/panel
      if [ -f $D/vol_antes ]; then
        cmd media_session volume --stream 3 --set "$(cat $D/vol_antes)" > /dev/null 2>&1
        rm -f $D/vol_antes
      fi
      ;;
    repouso)
      if dumpsys power | grep -q 'mWakefulness=Awake'; then input keyevent 26; fi
      ;;
  esac
}

ultimo=""
while true; do
  if [ -f "$CONF" ]; then
    agora=$(date +%H:%M)
    dia=$(date +%u)
    seg=$(date +%s)
    if [ "$agora" != "$ultimo" ]; then
      ultimo=$agora
      while read h d a; do
        if [ "$h" = "$agora" ]; then
          case "$d" in
            *"$dia"*) acao "$a" < /dev/null ;;
          esac
        fi
      done < "$CONF"
    fi
    if grep -q '^U ' "$CONF"; then
      : > $D/agenda.novo
      while read h d a; do
        if [ "$h" = "U" ]; then
          if [ "$seg" -ge "$d" ]; then
            acao "$a" < /dev/null
          else
            echo "$h $d $a" >> $D/agenda.novo
          fi
        else
          echo "$h $d $a" >> $D/agenda.novo
        fi
      done < "$CONF"
      cat $D/agenda.novo > "$CONF"
    fi
  fi
  sleep 15
done
