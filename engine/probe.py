import sys
from scapy.all import IP, TCP, UDP, ICMP, DNS, DNSQR, RandShort, sr1, conf

conf.verb = 0  # keep Scapy quiet


def tcp_probe(ip, port, timeout=2, retries=2):
    """Send TCP SYN. Return 'open', 'closed' or 'filtered'."""
    for _ in range(retries):
        reply = sr1(IP(dst=ip) / TCP(sport=RandShort(), dport=port, flags="S"),
                    timeout=timeout)
        if reply is None:
            continue  # no answer yet, try again
        if reply.haslayer(TCP):
            flags = int(reply[TCP].flags)
            if flags & 0x12 == 0x12:  # SYN and ACK set
                return "open"
            if flags & 0x04:          # RST set
                return "closed"
        if reply.haslayer(ICMP):      # e.g. administratively prohibited
            return "filtered"
    return "filtered"                 # silence on every try = dropped


def udp_probe(ip, port, timeout=2, retries=2):
    """Send one UDP packet (a real DNS query for port 53).
    UDP reply = open, ICMP port unreachable = closed, silence = filtered."""
    for _ in range(retries):
        pkt = IP(dst=ip) / UDP(sport=RandShort(), dport=port)
        if port == 53:
            pkt = pkt / DNS(rd=1, qd=DNSQR(qname="example.com"))
        reply = sr1(pkt, timeout=timeout)
        if reply is None:
            continue
        if reply.haslayer(UDP):
            return "open"
        if reply.haslayer(ICMP):
            if int(reply[ICMP].type) == 3 and int(reply[ICMP].code) == 3:
                return "closed"      # port unreachable: the packet got through
            return "filtered"        # other ICMP errors mean a firewall said no
    return "filtered"                # silence (can also be an open, silent service)


def run_probe(ip, port, proto="TCP"):
    return udp_probe(ip, port) if proto.upper() == "UDP" else tcp_probe(ip, port)


if __name__ == "__main__":
    ip, port = sys.argv[1], int(sys.argv[2])
    proto = sys.argv[3] if len(sys.argv) > 3 else "tcp"
    print("%s:%d/%s -> %s" % (ip, port, proto.lower(), run_probe(ip, port, proto)))
