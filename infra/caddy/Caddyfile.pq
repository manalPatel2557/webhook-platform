# Post-quantum TLS 1.3 edge listener (NFR-SEC-09): hybrid X25519MLKEM768 key exchange
# over Caddy 2.11 / Go 1.25+. Use with `--profile pq-tls` (`https://127.0.0.1:8443`).
{
	auto_https off
	admin off
	servers {
		trusted_proxies static private_ranges
		client_ip_headers CF-Connecting-IP
	}
}

:8443 {
	tls internal {
		protocols tls1.3
		curves x25519mlkem768 x25519 secp256r1
	}
	request_body {
		max_size 270336
	}
	header {
		Strict-Transport-Security "max-age=31536000; includeSubDomains"
		-Server
	}

	@metrics path /metrics /metrics/*
	respond @metrics 404

	@api path /v1/* /healthz /readyz /portal/redeem
	reverse_proxy @api api:8000 {
		header_up X-Forwarded-For {client_ip}
	}
	reverse_proxy dashboard:3000 {
		header_up X-Forwarded-For {client_ip}
	}
}
