## Manuelle Prüfung zu Issue #10

Alle Schritte bestanden.

📄 **Prüfungs-PDF:** [issue-10.pdf](https://github.com/remitoudic/job_wizard/blob/feat/10-free-llm-failover-providers/docs/testing/issue_10_manual_checks/issue-10.pdf) (enthält alle Schritte und Screenshots).

---

### Schritt 1: Anonyme Endpunkte ohne Authorization-Header (OVHcloud)

- **Aktion:** create_custom_openai_provider() mit api_key='' und strip_auth_header=True gegen lokalen OVH-Mock aufgerufen, der Authorization-Header mit HTTP 401 ablehnt.
- **Erwartet:** HTTP 200 OK und kein 'authorization'-Header auf der Leitung, selbst bei gesetztem OPENAI_API_KEY.
- **Ergebnis:** Bestanden. HTTP 200 auf /ovh/v1/chat/completions; kein Authorization-Header gesendet.

![Schritt 1: Anonyme Endpunkte ohne Authorization-Header (OVHcloud)](docs/testing/issue_10_manual_checks/schritt1.png)

### Schritt 2: Mehrstufiges Failover & Failover-Only-Disziplin

- **Aktion:** Anschreiben-Generierung mit Groq=429, AxForge=429 und OVH (anonym)=200 ausgeführt.
- **Erwartet:** Attempt 1 nutzt nur Groq; Tier-3-Provider werden erst nach 429 und nur mit model_1 aufgerufen; OVH liefert das Anschreiben.
- **Ergebnis:** Bestanden. Ablauf groq -> axforge -> ovh mit Einzelmodell-Failover; Gewinner: Ovh (Meta-Llama-3_3-70B-Instruct).

![Schritt 2: Mehrstufiges Failover & Failover-Only-Disziplin](docs/testing/issue_10_manual_checks/schritt2.png)

### Schritt 3: Reasoning-sichere max_tokens & Schutz vor leeren Antworten

- **Aktion:** Reasoning-Modelle (kilo-auto/free, openai/gpt-oss-120b) gegen den HTTP-Server aufgerufen und leere Antwort simuliert.
- **Erwartet:** Wire-Payload enthält max_tokens >= 1500 und leere Ausgaben werden mit ValueError abgewiesen.
- **Ergebnis:** Bestanden. kilo-auto/free=2000, gpt-oss-120b=2000 Tokens; leere Ausgabe abgewiesen.

![Schritt 3: Reasoning-sichere max_tokens & Schutz vor leeren Antworten](docs/testing/issue_10_manual_checks/schritt3.png)

### Schritt 4: CV-Parser-Failover bei HTTP 429 & Ollama-Fallback

- **Aktion:** CVParserService.\_structure_with_llm() mit Groq=429 -> AxForge=200 und anschließend AxForge=503 -> Ollama=200 getestet.
- **Erwartet:** Rate-Limit wird gemeldet und strukturiertes CVData wird über Failover bzw. Ollama geliefert.
- **Ergebnis:** Bestanden. Groq 429 -> AxForge sowie 503 -> lokales Ollama lieferten valides CVData.

![Schritt 4: CV-Parser-Failover bei HTTP 429 & Ollama-Fallback](docs/testing/issue_10_manual_checks/schritt4.png)

### Schritt 5: Produktions-Datenschutz-Gating (ENVIRONMENT=production)

- **Aktion:** get_failover_chain() und get_nvidia_config() unter ENVIRONMENT=production mit Standard-Flags und Opt-In geprüft.
- **Erwartet:** Kilo, keyloses OVH, OpenRouter :free und NVIDIA sind standardmäßig deaktiviert; AxForge, CLoD und OVH mit API-Key bleiben aktiv.
- **Ergebnis:** Bestanden. Standard-Produktionskette=['groq', 'axforge', 'clod'], NVIDIA=None; mit OVH_API_KEY=['groq', 'axforge', 'clod', 'ovh'].

![Schritt 5: Produktions-Datenschutz-Gating (ENVIRONMENT=production)](docs/testing/issue_10_manual_checks/schritt5.png)

### Schritt 6: Automatisierte Unit-Tests (98/98) & GitHub Actions CI

- **Aktion:** Backend-Unit-Test-Suite (tests/unit) im CI-äquivalenten Venv sowie GitHub Actions Run #51045746884 geprüft.
- **Erwartet:** Alle Unit-Tests und alle CI-Jobs (Backend Tests, Frontend Tests, Lint & Format) bestehen.
- **Ergebnis:** Bestanden. 98 passed, 15 warnings in 4.31s; GitHub Actions Run #51045746884 vollständig grün.

![Schritt 6: Automatisierte Unit-Tests (98/98) & GitHub Actions CI](docs/testing/issue_10_manual_checks/schritt6.png)
