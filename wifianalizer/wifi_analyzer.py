#!/usr/bin/env python3
"""
Cross-platform WiFi Analysis Script
Analyzes WiFi performance metrics including RSSI, throughput, latency, and more.
"""

import json
import time
import platform
import glob
import re
import subprocess
import threading
import argparse
from datetime import datetime
from typing import Dict, Any, Optional
import os
import sys

class WiFiAnalyzer:
    def __init__(self, interface: str = None, iperf_server: str = None, x: float = None, y: float = None):
        self.os_type = platform.system().lower()
        self.interface = interface or self._get_default_interface()
        self.iperf_server = iperf_server
        self.x = x
        self.y = y
        self.results = []
        
    def _get_default_interface(self) -> str:
        """Get default WiFi interface based on OS"""
        if self.os_type == "darwin":  # macOS
            return "en0"
        elif self.os_type == "linux":
            # Wireless adapters have this folder, whatever they are called (wlan0, wlp3s0...)
            found = sorted(glob.glob("/sys/class/net/*/wireless"))
            return found[0].split("/")[4] if found else "wlan0"
        elif self.os_type == "windows":
            return "Wi-Fi"  # Default Windows WiFi adapter name
        return "wlan0"
    
    def get_wifi_info(self) -> Dict[str, Any]:
        """Get WiFi connection information based on OS"""
        try:
            if self.os_type == "darwin":
                return self._get_macos_wifi_info()
            elif self.os_type == "linux":
                return self._get_linux_wifi_info()
            elif self.os_type == "windows":
                return self._get_windows_wifi_info()
            else:
                raise OSError(f"Unsupported OS: {self.os_type}")
        except Exception as e:
            print(f"Error getting WiFi info: {e}")
            return {}
    
    def _get_macos_wifi_info(self) -> Dict[str, Any]:
        """Get WiFi info on macOS.

        The legacy `airport -I` utility was removed by Apple in macOS 14.4+,
        so this parses `system_profiler SPAirPortDataType` instead. That
        exposes signal/noise, channel, tx rate, MCS and PHY mode without
        elevated privileges. SSID/BSSID are reported as "<redacted>" by macOS
        unless the running app has been granted Location Services permission
        (or the command is run with sudo).
        """
        try:
            result = subprocess.run(['system_profiler', 'SPAirPortDataType'],
                                  capture_output=True, text=True, check=True)

            wifi_info = {}
            in_current = False
            ssid = 'N/A'
            for raw in result.stdout.split('\n'):
                line = raw.strip()
                if line == 'Current Network Information:':
                    in_current = True
                    ssid = None  # next labelled line is the SSID
                    continue
                if not in_current:
                    continue
                # The block ends at the next section header.
                if line in ('Other Local Wi-Fi Networks:', 'awdl0:') or \
                        (line.endswith(':') and 'Network Information' in line):
                    break
                if not line:
                    continue
                if ssid is None and line.endswith(':') and ':' not in line[:-1]:
                    # First labelled line inside the block is the SSID name.
                    ssid = line[:-1]
                    continue
                if ':' in line:
                    key, value = line.split(':', 1)
                    wifi_info[key.strip()] = value.strip()

            # Signal / Noise comes as "-56 dBm / -90 dBm".
            rssi = 'N/A'
            noise = 'N/A'
            sig_noise = wifi_info.get('Signal / Noise', '')
            if '/' in sig_noise:
                sig_part, noise_part = sig_noise.split('/', 1)
                rssi = self._safe_int(sig_part.replace('dBm', '').strip())
                noise = self._safe_int(noise_part.replace('dBm', '').strip())

            # Channel comes as "149 (5GHz, 80MHz)" -> number, band, width.
            channel_raw = wifi_info.get('Channel', 'N/A')
            channel = channel_raw
            band = 'N/A'
            channel_width = 'N/A'
            if '(' in channel_raw:
                channel = channel_raw.split('(')[0].strip()
                inside = channel_raw.split('(', 1)[1].rstrip(')')
                parts = [p.strip() for p in inside.split(',')]
                if parts:
                    band = parts[0]  # e.g. "5GHz"
                if len(parts) > 1:
                    channel_width = parts[1]  # e.g. "80MHz"

            return {
                'ssid': ssid or 'N/A',
                'bssid': 'N/A',  # not exposed by system_profiler without permission
                'rssi': rssi,
                'noise': noise,
                'channel': channel,
                'band': band,
                'channel_width': channel_width,
                'cc': wifi_info.get('Country Code', 'N/A'),
                'phy_mode': wifi_info.get('PHY Mode', 'N/A'),
                'tx_rate': wifi_info.get('Transmit Rate', 'N/A'),
                'mcs': wifi_info.get('MCS Index', 'N/A')
            }
        except Exception as e:
            print(f"Error getting macOS WiFi info: {e}")
            return {}
    
    def _get_linux_wifi_info(self) -> Dict[str, Any]:
        """Get WiFi info on Linux using iw command"""
        try:
            result = subprocess.run(['iw', 'dev', self.interface, 'link'], 
                                  capture_output=True, text=True, check=True)
            
            wifi_info = {}
            for line in result.stdout.split('\n'):
                line = line.strip()
                if line.startswith('Connected to '):
                    wifi_info['bssid'] = line.split()[2]
                elif 'SSID:' in line:
                    wifi_info['ssid'] = line.split('SSID: ')[1]
                elif 'freq:' in line:
                    wifi_info['frequency'] = line.split('freq: ')[1].split()[0]
                elif signal := re.match(r'signal:\s+(-?\d+)(?:\s|$)', line):
                    wifi_info['rssi'] = int(signal.group(1))
                elif 'tx bitrate:' in line:
                    wifi_info['tx_rate'] = line.split('tx bitrate: ')[1]
            
            # Get additional info from iwconfig
            try:
                iwconfig_result = subprocess.run(['iwconfig', self.interface], 
                                               capture_output=True, text=True, check=True)
                # Parse iwconfig output for additional details
            except:
                pass
            
            return {
                'ssid': wifi_info.get('ssid', 'N/A'),
                'bssid': wifi_info.get('bssid', 'N/A'),
                'rssi': wifi_info.get('rssi', 'N/A'),
                'frequency': wifi_info.get('frequency', 'N/A'),
                'tx_rate': wifi_info.get('tx_rate', 'N/A')
            }
        except Exception as e:
            print(f"Error getting Linux WiFi info: {e}")
            return {}
    
    def _get_windows_wifi_info(self) -> Dict[str, Any]:
        """Get WiFi info on Windows using netsh command"""
        try:
            result = subprocess.run(['netsh', 'wlan', 'show', 'interfaces'],
                                  capture_output=True, text=True, errors='replace', check=True)
            return self._parse_netsh(result.stdout, self.interface)
        except Exception as e:
            print(f"Error getting Windows WiFi info: {e}")
            return {}
    
    @staticmethod
    def _parse_netsh(output: str, interface: str = None) -> Dict[str, Any]:
        """Read `netsh wlan show interfaces`, which Windows prints in its own language.

        SSID, BSSID, "GHz" and "%" are the same everywhere; the other names are
        matched in English and Spanish.
        """
        blocks = []
        for raw in output.split('\n'):
            if ':' not in raw:
                continue
            key, value = (part.strip() for part in raw.split(':', 1))
            key = key.lower()
            if key in ('name', 'nombre'):
                blocks.append({'name': value})
            elif blocks and value:
                blocks[-1].setdefault(key, value)
        connected = [b for b in blocks if 'ssid' in b]
        info = next((b for b in connected if b['name'] == interface), connected[0] if connected else {})

        def find(*names):
            return next((v for k, v in info.items() if any(k.startswith(n) for n in names)), 'N/A')

        percent = next((v.rstrip('% ') for v in info.values() if re.fullmatch(r'\d+\s*%', v)), None)
        rssi = find('rssi')
        if rssi == 'N/A' and percent is not None:
            rssi = int(percent) / 2 - 100        # Windows defines quality this way: 0% is -100 dBm, 100% is -50
        channel = find('channel', 'canal')
        band = next((v.replace(' ', '') for v in info.values() if re.fullmatch(r'[\d.,]+\s*GHz', v)), 'N/A')
        if band == 'N/A' and channel.isdigit():
            band = '2.4GHz' if int(channel) <= 14 else '5GHz'      # versions that omit it predate 6 GHz
        return {
            'ssid': info.get('ssid', 'N/A'),
            'bssid': find('bssid', 'ap bssid'),
            'rssi': rssi if rssi == 'N/A' else int(float(rssi)),
            'signal': f'{percent}%' if percent is not None else 'N/A',
            'channel': channel,
            'band': band,
            'tx_rate': find('transmit rate', 'velocidad de transmisi'),
            'rx_rate': find('receive rate', 'velocidad de recepci'),
        }

    def _safe_int(self, value: str) -> int:
        """Safely convert string to int"""
        try:
            return int(value)
        except:
            return 0
    
    def get_gateway_ip(self) -> Optional[str]:
        """Get default gateway IP address"""
        try:
            if self.os_type == "windows":
                # The routing table has no words to translate: network, mask, gateway, interface, metric.
                result = subprocess.run(['route', 'print', '-4', '0.0.0.0'],
                                      capture_output=True, text=True, errors='replace')
                routes = [line.split() for line in result.stdout.split('\n')]
                routes = [r for r in routes if len(r) == 5 and r[:2] == ['0.0.0.0', '0.0.0.0'] and r[4].isdigit()]
                if routes:
                    return min(routes, key=lambda r: int(r[4]))[2]
            else:
                if self.os_type == "darwin":
                    result = subprocess.run(['route', '-n', 'get', 'default'], 
                                          capture_output=True, text=True)
                    for line in result.stdout.split('\n'):
                        if 'gateway:' in line:
                            return line.split('gateway: ')[1].strip()
                else:  # Linux
                    result = subprocess.run(['ip', 'route', 'show', 'default'], 
                                          capture_output=True, text=True)
                    if result.stdout:
                        return result.stdout.split()[2]
        except Exception as e:
            print(f"Error getting gateway IP: {e}")
        return None
    
    def measure_latency(self, target: str, count: int = 10) -> Dict[str, Any]:
        """Measure ping latency, jitter, and packet loss"""
        try:
            if self.os_type == "windows":
                cmd = ['ping', '-n', str(count), target]
            else:
                cmd = ['ping', '-c', str(count), target]
            
            result = subprocess.run(cmd, capture_output=True, text=True, errors='replace')
            
            # Parse ping results
            lines = result.stdout.split('\n')
            times = []
            packets_sent = count
            packets_received = 0
            
            for line in lines:
                # "time=4.2 ms", "time<1ms" and, on a system in Spanish, "tiempo=4ms"
                reply = re.search(r'\S([=<])(\d+(?:[.,]\d+)?)\s*m', line)
                if reply:
                    packets_received += 1
                    times.append(float(reply.group(2).replace(',', '.')))
            
            if times:
                avg_latency = sum(times) / len(times)
                min_latency = min(times)
                max_latency = max(times)
                
                # Calculate jitter (standard deviation)
                if len(times) > 1:
                    variance = sum((x - avg_latency) ** 2 for x in times) / (len(times) - 1)
                    jitter = variance ** 0.5
                else:
                    jitter = 0
            else:
                avg_latency = min_latency = max_latency = jitter = 0
            
            packet_loss = ((packets_sent - packets_received) / packets_sent) * 100
            
            return {
                'target': target,
                'packets_sent': packets_sent,
                'packets_received': packets_received,
                'packet_loss_percent': packet_loss,
                'avg_latency_ms': avg_latency,
                'min_latency_ms': min_latency,
                'max_latency_ms': max_latency,
                'jitter_ms': jitter
            }
        except Exception as e:
            print(f"Error measuring latency: {e}")
            return {}
    
    def measure_throughput(self, server: str, duration: int = 10) -> Dict[str, Any]:
        """Measure throughput using iperf3"""
        if not server:
            return {'error': 'No iperf3 server specified'}
        
        results = {}

        def _iperf_error(stdout, stderr):
            """Pull iperf3's own error message out of its JSON or stderr."""
            try:
                data = json.loads(stdout)
                if data.get('error'):
                    return data['error']
            except (ValueError, TypeError):
                pass
            return (stderr or stdout or 'unknown error').strip()

        # Test TCP throughput
        try:
            cmd = ['iperf3', '-c', server, '-t', str(duration), '-J']
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=duration + 10)

            if result.returncode == 0:
                tcp_data = json.loads(result.stdout)
                if 'end' in tcp_data and 'sum_received' in tcp_data['end']:
                    results['tcp_throughput_mbps'] = tcp_data['end']['sum_received']['bits_per_second'] / 1e6
                    results['tcp_retransmits'] = tcp_data['end']['sum_sent'].get('retransmits', 0)
                    print(f"  TCP: {results['tcp_throughput_mbps']:.1f} Mbps")
            else:
                msg = _iperf_error(result.stdout, result.stderr)
                results['tcp_error'] = msg
                print(f"  TCP test failed: {msg}")
        except FileNotFoundError:
            results['tcp_error'] = "iperf3 not installed on this machine (client side)"
            print("  iperf3 not found — install it on this machine to enable throughput tests.")
        except subprocess.TimeoutExpired:
            results['tcp_error'] = 'TCP test timed out'
            print(f"  TCP test timed out connecting to {server}:5201")
        except Exception as e:
            results['tcp_error'] = str(e)
            print(f"  TCP test error: {e}")

        # Test UDP throughput
        try:
            cmd = ['iperf3', '-c', server, '-u', '-t', str(duration), '-b', '100M', '-J']
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=duration + 10)

            if result.returncode == 0:
                udp_data = json.loads(result.stdout)
                if 'end' in udp_data and 'sum' in udp_data['end']:
                    results['udp_throughput_mbps'] = udp_data['end']['sum']['bits_per_second'] / 1e6
                    results['udp_jitter_ms'] = udp_data['end']['sum'].get('jitter_ms', 0)
                    results['udp_lost_percent'] = udp_data['end']['sum'].get('lost_percent', 0)
                    print(f"  UDP: {results['udp_throughput_mbps']:.1f} Mbps, "
                          f"loss {results['udp_lost_percent']:.1f}%")
            else:
                msg = _iperf_error(result.stdout, result.stderr)
                results['udp_error'] = msg
                print(f"  UDP test failed: {msg}")
        except FileNotFoundError:
            results['udp_error'] = "iperf3 not installed on this machine (client side)"
        except subprocess.TimeoutExpired:
            results['udp_error'] = 'UDP test timed out'
            print(f"  UDP test timed out connecting to {server}:5201")
        except Exception as e:
            results['udp_error'] = str(e)
            print(f"  UDP test error: {e}")

        return results
    
    def analyze_once(self) -> Dict[str, Any]:
        """Perform a single WiFi analysis"""
        timestamp = datetime.now().isoformat()
        
        print(f"[{timestamp}] Starting WiFi analysis...")
        if self.x is not None and self.y is not None:
            print(f"Location: x={self.x}, y={self.y}")
        
        # Get WiFi information
        wifi_info = self.get_wifi_info()
        
        # Get gateway IP for latency testing
        gateway_ip = self.get_gateway_ip()
        
        # Measure latency to gateway
        latency_info = {}
        if gateway_ip:
            print(f"Measuring latency to gateway: {gateway_ip}")
            latency_info = self.measure_latency(gateway_ip)
        
        # Measure throughput if iperf server is specified
        throughput_info = {}
        if self.iperf_server:
            print(f"Measuring throughput to: {self.iperf_server}")
            throughput_info = self.measure_throughput(self.iperf_server)
        
        # Combine all results
        analysis_result = {
            'timestamp': timestamp,
            'coordinates': {
                'x': self.x,
                'y': self.y
            },
            'os': self.os_type,
            'interface': self.interface,
            'wifi_info': wifi_info,
            'gateway_ip': gateway_ip,
            'latency': latency_info,
            'throughput': throughput_info
        }
        
        return analysis_result
    
    def continuous_monitor(self, interval: int = 30, duration: int = None):
        """Continuously monitor WiFi performance"""
        start_time = time.time()
        iteration = 1
        
        try:
            while True:
                print(f"\n=== Analysis Iteration {iteration} ===")
                
                result = self.analyze_once()
                self.results.append(result)
                
                # Save results to JSON file
                self.save_results()
                
                iteration += 1
                
                # Check if duration limit reached
                if duration and (time.time() - start_time) >= duration:
                    break
                
                print(f"Waiting {interval} seconds until next analysis...")
                time.sleep(interval)
                
        except KeyboardInterrupt:
            print("\nMonitoring stopped by user")
        except Exception as e:
            print(f"Error in continuous monitoring: {e}")
    
    def save_results(self, filename: str = None):
        """Save analysis results to JSON file"""
        if not filename:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"wifi_analysis_{timestamp}.json"
        
        try:
            with open(filename, 'w') as f:
                json.dump(self.results, f, indent=2, default=str)
            print(f"Results saved to: {filename}")
        except Exception as e:
            print(f"Error saving results: {e}")

def main():
    parser = argparse.ArgumentParser(description="Cross-platform WiFi Network Analyzer")
    parser.add_argument('--interface', '-i', help='WiFi interface name')
    parser.add_argument('--iperf-server', '-s', help='iperf3 server IP for throughput testing')
    parser.add_argument('--x', type=float, help='X coordinate for location tracking')
    parser.add_argument('--y', type=float, help='Y coordinate for location tracking')
    parser.add_argument('--interval', '-t', type=int, default=30, 
                       help='Monitoring interval in seconds (default: 30)')
    parser.add_argument('--duration', '-d', type=int, 
                       help='Total monitoring duration in seconds')
    parser.add_argument('--once', action='store_true', 
                       help='Run analysis once and exit')
    parser.add_argument('--output', '-o', help='Output JSON filename')
    
    args = parser.parse_args()
    
    # Create analyzer instance
    analyzer = WiFiAnalyzer(interface=args.interface, iperf_server=args.iperf_server, x=args.x, y=args.y)
    
    print("WiFi Network Analyzer")
    print("===================")
    print(f"OS: {analyzer.os_type}")
    print(f"Interface: {analyzer.interface}")
    if args.iperf_server:
        print(f"iperf3 server: {args.iperf_server}")
    if args.x is not None and args.y is not None:
        print(f"Coordinates: x={args.x}, y={args.y}")
    print()
    
    if args.once:
        # Single analysis
        result = analyzer.analyze_once()
        analyzer.results.append(result)
        analyzer.save_results(args.output)
        
        # Print summary
        print("\n=== Analysis Summary ===")
        wifi = result.get('wifi_info', {})
        print(f"SSID: {wifi.get('ssid', 'N/A')}")
        print(f"BSSID: {wifi.get('bssid', 'N/A')}")
        print(f"Signal: {wifi.get('rssi', wifi.get('signal', 'N/A'))}")
        
        latency = result.get('latency', {})
        if latency:
            print(f"Avg Latency: {latency.get('avg_latency_ms', 'N/A')} ms")
            print(f"Packet Loss: {latency.get('packet_loss_percent', 'N/A')}%")
        
        throughput = result.get('throughput', {})
        if throughput:
            print(f"TCP Throughput: {throughput.get('tcp_throughput_mbps', 'N/A')} Mbps")
            print(f"UDP Throughput: {throughput.get('udp_throughput_mbps', 'N/A')} Mbps")
    else:
        # Continuous monitoring
        analyzer.continuous_monitor(interval=args.interval, duration=args.duration)
        if args.output:
            analyzer.save_results(args.output)

if __name__ == "__main__":
    main()
