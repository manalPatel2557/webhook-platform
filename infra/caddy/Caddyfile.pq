# Post-quantum TLS 1.3 edge listener (NFR-SEC-09): hybrid X25519MLKEM768 key exchange
# over Caddy 2.11 / Go 1.25+. Use with `--profile pq-tls` (`https://127.0.0.1:8443`).
{
	auto_https disable_redirects  # `off` would also issue no certificate
	skip_install_trust
	# one certificate, from Caddy's own CA, for every name and for clients that send none
	default_sni localhost
	fallback_sni localhost
	admin off
	servers {
		trusted_proxies static private_ranges
		client_ip_headers CF-Connecting-IP
	}
}

localhost:8443, :8443 {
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

	# the C.8.3 error shape for the one error Caddy answers itself
	handle_errors 413 {
		# site headers do not reach responses built here, so repeat them
		header {
			Content-Type application/json
			Cache-Control no-store
			Strict-Transport-Security "max-age=31536000; includeSubDomains"
			-Server
		}
		respond `{"error":{"code":"payload_too_large","message":"The request body is above 270336 bytes.","request_id":null}}` 413
	}
}
