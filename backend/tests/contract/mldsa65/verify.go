// FR-SEC-08: verify `mldsa65` fixtures independently using Cloudflare CIRCL FIPS 204 ML-DSA-65.
package main

import (
	"crypto/sha256"
	"encoding/base64"
	"encoding/json"
	"fmt"
	"os"
	"strings"

	"github.com/cloudflare/circl/sign/mldsa/mldsa65"
)

type fixture struct {
	Name       string            `json:"name"`
	EndpointID string            `json:"endpoint_id"`
	PublicKey  string            `json:"public_key"`
	Headers    map[string]string `json:"headers"`
	Body       string            `json:"body"`
	Valid      bool              `json:"valid"`
}

func check(c fixture) bool {
	rawPub, err := base64.StdEncoding.DecodeString(strings.TrimPrefix(c.PublicKey, "whpk_"))
	if err != nil {
		return false
	}
	var pk mldsa65.PublicKey
	if err := pk.UnmarshalBinary(rawPub); err != nil {
		return false
	}
	signed := fmt.Sprintf(
		"%s.%s.%s.%s",
		c.EndpointID,
		c.Headers["webhook-id"],
		c.Headers["webhook-timestamp"],
		c.Body,
	)
	digest := sha256.Sum256([]byte(signed))
	for _, token := range strings.Split(c.Headers["webhook-signature"], " ") {
		scheme, val, ok := strings.Cut(token, ",")
		if !ok || scheme != "mldsa65" {
			continue
		}
		sig, err := base64.StdEncoding.DecodeString(val)
		if err != nil {
			continue
		}
		if mldsa65.Verify(&pk, digest[:], nil, sig) {
			return true
		}
	}
	return false
}

func main() {
	raw, err := os.ReadFile(os.Args[1])
	if err != nil {
		panic(err)
	}
	var cases []fixture
	if err := json.Unmarshal(raw, &cases); err != nil {
		panic(err)
	}
	failed := 0
	for _, c := range cases {
		ok := check(c)
		status := "PASS"
		if ok != c.Valid {
			status = "FAIL"
			failed++
		}
		fmt.Printf("%s go-mldsa65: %s (verified=%t)\n", status, c.Name, ok)
	}
	if failed > 0 || len(cases) == 0 {
		os.Exit(1)
	}
}
