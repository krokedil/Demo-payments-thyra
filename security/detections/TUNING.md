# TUNING — finjustering av regler

Varför trösklar och parametrar ser ut som de gör. Det här är spåret som visar att trösklarna är
valda, inte gissade. Varje rad: regel, ändring, orsak.

| Datum | Regel | Parameter | Val | Orsak |
|---|---|---|---|---|
| 2026-12-02 | KDP-001 | Tröskel | ≥ 3 ogiltiga signaturer / klient / 10 min | ≥ 2 skulle larma på en kund som laddar om en gammal bokmärkt länk. ≥ 3 kräver uppsåt. Ett missat angrepp fångas ändå, för angriparen fortsätter. |
| 2026-12-02 | KDP-003 | Tröskel | ≥ 5 olika nekade ordrar / klient / 15 min | En vanlig kund kan göra om en misslyckad betalning ett par gånger. ≥ 5 OLIKA ordrar skiljer det från card testing. |
| 2026-12-02 | KDP-004 | Fönster | ≥ 2 godkännanden / order / 60 s | En order godkänns exakt en gång; 60 s täcker en race utan att slå ihop två skilda, legitima betalförsök långt isär i tid. |
| 2026-12-02 | KDP-005 | Tröskel | ≥ 5 ogiltiga order-returer / klient / 10 min | En kund träffar aldrig en order som inte är dess egen; marginal för en enstaka gammal länk. |
| 2026-12-08 | KDP-002 | Villkor | Tog bort `previous_status == "failed"` | Baseline-scenariot "nekad, sedan godkänd" gav falsklarm — det är ett giltigt WooCommerce-flöde. Bara `cancelled` är replay. |
| 2026-12-08 | KDP-004 | Gruppering | `by order_id` (inte `order_id, client`) | Gruppering på client missade ett race där de parallella returerna kom från olika klienter. |
| 2026-12-08 | KDP-006 | Känslighet | `series_decompose_anomalies(..., 2.5)` | Standardtröskel. Sänks om verkliga toppar missas, höjs om kampanjer/helgtoppar ger brus. Kräver baseline över flera dygn innan den kan finjusteras på riktigt. |
| 2026-12-08 | KDP-006 | Volymgolv | `Total >= 20` / timme (v1.1) | En lugn timme med ett par köp kan ge hög andel nekade på slump (1 av 2 = 50 %) och larma utan att något hänt. Golvet kräver meningsfull volym innan en avvikelse räknas. Minskar FP på lågtrafik. |
| 2026-12-09 | KDP-007 | Tröskel | ≥ 1 enumerering **och** ≥ 1 signaturfel / klient / 15 min | Till skillnad från tröskelreglerna är det *kombinationen* som är signalen, inte upprepning. En kund gör varken det ena eller det andra, så ett av varje räcker – och gör att regeln slår tidigare än KDP-001/005. |

## Hur en tröskel ändras

1. Observera falsklarm eller missar i validering/drift.
2. Skriv hypotesen för ändringen och kör om `kustainer/run_kql.py` mot attack + baseline.
3. Höj regelns version i `.kql`, notera här och i [CHANGELOG.md](CHANGELOG.md).

## Att jaga falska positiva

En falsk positiv är en regel som larmar på något legitimt. Tre nivåer, billigast först:

1. **Före drift:** `kustainer/run_kql.py` kräver att ingen regel larmar på `baseline`. Larmar en
   regel där är det en FP – rätta innan den når Sentinel.
2. **I Sentinel:** klassificera varje stängd incident (`True / Benign / False Positive`) med orsak,
   så FP-frekvensen blir mätbar.
3. **I rådata:** kör frågorna i [false-positives.kql](false-positives.kql).

Viktigaste hävstången: **testtrafik har ett värde i `run`, verklig trafik har tomt `run`.** Med
`where isempty(run)` ser du vad en regel skulle larma på i skarp drift utan att dina egna
testkörningar grumlar bilden – och kan sätta trösklar på verklig data (p95/max) i stället för att
gissa. Vanligaste FP-orsaken är proxy/NAT: många äkta kunder delar en `client`-hash och ser ut som
en angripare (fråga 4 i filen listar kandidater för en undantagslista).
