#!/bin/sh
# 기능 검사용 system.sh — /tmp/func_sysinfo 내용(없으면 기본 줄)
if [ -f /tmp/func_sysinfo ]; then cat /tmp/func_sysinfo; else
echo 10000000abcdef12,piBo_261215v1,3725.5,48.3\'C,1838000,1500000,192.168.0.10,,pibo,!pibo0314,,wpa-psk; fi
