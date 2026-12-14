// NFR-COMP-01: verify the fixtures with the official Go library (standard-webhooks).
package main

import (
	"encoding/json"
	"fmt"
	"net/http"
	"os"

	standardwebhooks "github.com/standard-webhooks/standard-webhooks/libraries/go"
)

type fixture struct {
	Name    string            `json:"name"`
	Secret  string            `json:"secret"`
	Headers map[string]string `json:"headers"`
	Body    string            `json:"body"`
	Valid   bool              `json:"valid"`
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
		wh, err := standardwebhooks.NewWebhook(c.Secret)
		if err != nil {
			panic(err)
		}
		headers := http.Header{}
		for k, v := range c.Headers {
			headers.Set(k, v)
		}
		ok := wh.Verify([]byte(c.Body), headers) == nil
		status := "PASS"
		if ok != c.Valid {
			status = "FAIL"
			failed++
		}
		fmt.Printf("%s go: %s (verified=%t)\n", status, c.Name, ok)
	}
	if failed > 0 || len(cases) == 0 {
		os.Exit(1)
	}
}
