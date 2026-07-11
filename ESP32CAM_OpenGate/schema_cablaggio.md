# Schema di Cablaggio - OpenGate ESP32-CAM

Questo documento descrive in dettaglio le connessioni hardware necessarie per il corretto funzionamento del sistema **OpenGate v5.3**, basato sulla scheda di sviluppo **ESP32-CAM (AI-Thinker)**.

---

## 📋 Elenco dei Componenti Utilizzati

1.  **Microcontrollore**: Modulo **ESP32-CAM (AI-Thinker)** (senza utilizzo di scheda MicroSD).
2.  **Sensore di Distanza**: **VL53L1X** (Time-of-Flight laser) di Pololu o compatibile.
3.  **Sensore di Luce Ambientale**: **BH1750** (luxmetro I2C).
4.  **Display Informativo**: Display **OLED SSD1306** (risoluzione 128x32, interfaccia I2C).
5.  **Attuatori**: Modulo **Relè a 2 Canali** (5V con optoisolamento).
    *   *Canale 1*: Azionamento Cancello (`RELAY_GATE`).
    *   *Canale 2*: Controllo Luce/Semaforo (`RELAY_LIGHT`).
6.  **Interfaccia Utente**: **Pulsante normalmente aperto (N.O.)** per Test Hardware e Factory Reset.
7.  **Alimentazione**: Alimentatore stabilizzato **5V DC con almeno 2 Ampere** di erogazione.

---

## ⚡ Tabella di Cablaggio Dettagliata

### 1. Bus I2C Condiviso (Sensori e Display)
Tutti i componenti I2C condividono le linee SDA e SCL dell'ESP32-CAM (cablaggio in parallelo). L'alimentazione a 3.3V fornita dal regolatore interno dell'ESP32-CAM è sufficiente per questi 3 dispositivi.

| Componente | Pin del Componente | Pin ESP32-CAM | Funzione | Note |
| :--- | :--- | :--- | :--- | :--- |
| **VL53L1X** (Distanza) | `VIN` / `VCC` | **3.3V** | Alimentazione logica | Erogata dall'ESP32-CAM |
| | `GND` | **GND** | Riferimento massa | Comune |
| | `SDA` | **GPIO 15** | Linea Dati I2C | Condivisa sul bus |
| | `SCL` | **GPIO 14** | Linea Clock I2C | Condivisa sul bus |
| **BH1750** (Luce) | `VCC` | **3.3V** | Alimentazione logica | Erogata dall'ESP32-CAM |
| | `GND` | **GND** | Riferimento massa | Comune |
| | `SDA` | **GPIO 15** | Linea Dati I2C | Condivisa sul bus |
| | `SCL` | **GPIO 14** | Linea Clock I2C | Condivisa sul bus |
| | `ADDR` | **GND** (o scollegato) | Selezione Indirizzo | Fissa l'indirizzo I2C su `0x23` |
| **SSD1306** (Display) | `VCC` | **3.3V** | Alimentazione logica | Erogata dall'ESP32-CAM |
| | `GND` | **GND** | Riferimento massa | Comune |
| | `SDA` | **GPIO 15** | Linea Dati I2C | Condivisa sul bus |
| | `SCL` | **GPIO 14** | Linea Clock I2C | Condivisa sul bus |

---

### 2. Modulo Relè a 2 Canali (Optoisolato)
Per garantire stabilità al microcontrollore e impedire che i picchi induttivi delle bobine dei relè (back-EMF) o la corrente di attivazione provochino il riavvio o il blocco dell'ESP32-CAM, **si raccomanda vivamente il collegamento optoisolato con doppia alimentazione**:
1.  **Rimuovere il jumper giallo** presente sulla scheda relè (solitamente serigrafato come `VCC-JDVCC`).
2.  Effettuare i collegamenti come descritto di seguito:

| Pin Modulo Relè | Collegamento | Destinazione / Origine | Note |
| :--- | :--- | :--- | :--- |
| **JD-VCC** | **5V Alimentatore** | Direttamente dal polo positivo dell'alimentatore | Alimenta le bobine dei relè a 5V |
| **VCC** | **3.3V ESP32-CAM** | Uscita 3.3V della scheda ESP32-CAM | Riferimento per gli optoisolatori di controllo |
| **GND** | **GND ESP32-CAM** | Massa dell'ESP32-CAM | Massa comune di controllo |
| **IN1** | **GPIO 13** | Output `RELAY_GATE` dell'ESP32-CAM | Attiva il relè del Cancello (contatti C/NO) |
| **IN2** | **GPIO 2** | Output `RELAY_LIGHT` dell'ESP32-CAM | Attiva il relè del Semaforo (contatti C/NO) |

> [!WARNING]
> **Nota sui Relè Active Low**: Il modulo relè si attiva a livello logico basso (`LOW`). Poiché il **GPIO 2** è uno strapping pin dell'ESP32-CAM (che deve rimanere fluttuante o basso al boot), all'avvio della scheda il relè del semaforo potrebbe eccitarsi per una frazione di secondo prima che il firmware imposti il pin a `HIGH` (spento). Questo comportamento è normale ed è gestito via software nel modulo `setup()`.

---

### 3. Pulsante di Test e Factory Reset
Il pulsante normalmente aperto (N.O.) viene utilizzato per attivare la modalità diagnostica o resettare le impostazioni di fabbrica (Wi-Fi e server URL).

| Elemento | Pin 1 Pulsante | Pin 2 Pulsante | Note |
| :--- | :--- | :--- | :--- |
| **Pulsante Reset/Test** | **GPIO 12** | **GND** | Configurato con pull-up interna (`INPUT_PULLUP`). |

> [!CAUTION]
> **Attenzione all'avvio**: Il **GPIO 12** è uno strapping pin fondamentale per il voltaggio della memoria Flash interna dell'ESP32. Se si tiene premuto il pulsante (collegando quindi il GPIO 12 a GND) *mentre si accende l'alimentatore*, la scheda non si avvierà fornendo l'errore `flash read err`. Il pulsante va premuto solo dopo che la scheda ha completato la fase iniziale di boot, oppure tenuto premuto a sistema già operativo per oltre 5 secondi per effettuare il Factory Reset.

---

### 4. Alimentazione di Sistema
Per prevenire riavvii improvvisi (brownout) durante la trasmissione dati Wi-Fi e l'accensione simultanea del Flash LED a bordo della scheda (GPIO 4), è fondamentale dimensionare correttamente l'alimentatore.

| Alimentatore 5V (2A min) | Collegamento su ESP32-CAM | Collegamento su Modulo Relè | Note |
| :--- | :--- | :--- | :--- |
| **Polo Positivo (5V+)** | Pin **5V** | Pin **JD-VCC** | Assicurarsi di usare cavi di sezione adeguata. |
| **Polo Negativo (GND-)** | Pin **GND** | *Scollegare da GND bobine (gestito da optoisolamento)* | La massa dell'ESP32-CAM fa da riferimento comune per sensori, display e pulsante. |

---

## 🗺️ Schema a Blocchi dei Collegamenti (Mermaid Diagram)

```mermaid
graph TD
    %% Nodes definition
    subgraph Power ["🔌 Alimentazione"]
        PS[Alimentatore 5V >= 2A]:::power
    end

    subgraph ESP32CAM ["📷 ESP32-CAM (AI-Thinker)"]
        Pin5V[Pin 5V]:::power
        Pin3V3[Pin 3.3V]:::power33
        PinGND[Pin GND]:::gnd
        GPIO15[GPIO 15 - SDA]:::i2c
        GPIO14[GPIO 14 - SCL]:::i2c
        GPIO13[GPIO 13 - GATE]:::output
        GPIO2[GPIO 2 - LIGHT]:::output
        GPIO12[GPIO 12 - TEST]:::input
    end

    subgraph Sensori ["📡 Sensori & Display (I2C)"]
        TOF[Sensore Distanza VL53L1X]:::i2c_dev
        LIGHT[Sensore Luce BH1750]:::i2c_dev
        OLED[Display OLED SSD1306]:::i2c_dev
    end

    subgraph Attuatori ["🎛️ Modulo Relè 2 Canali (Optoisolato)"]
        JDVCC[Pin JD-VCC]:::power
        VCC[Pin VCC]:::power33
        GND[Pin GND]:::gnd
        IN1[Pin IN1 - Cancello]:::output
        IN2[Pin IN2 - Semaforo]:::output
    end

    subgraph Inputs ["🔘 Pulsanti"]
        BTN[Pulsante N.O. Test/Reset]:::input_dev
    end

    %% Connections
    %% 5V Power Lines (Red)
    PS -->|5V Positive| Pin5V
    PS -->|5V Positive| JDVCC
    linkStyle 0,1 stroke:#ff0000,stroke-width:2px;

    %% GND Lines (Black/Gray)
    PS -->|GND Negative| PinGND
    PinGND --> TOF
    PinGND --> LIGHT
    PinGND --> OLED
    PinGND --> GND
    PinGND --> BTN
    linkStyle 2,3,4,5,6,7 stroke:#555555,stroke-width:2px;

    %% 3.3V Power Lines (Orange)
    Pin3V3 --> TOF
    Pin3V3 --> LIGHT
    Pin3V3 --> OLED
    Pin3V3 --> VCC
    linkStyle 8,9,10,11 stroke:#ffa500,stroke-width:2px;

    %% I2C Bus Lines (Blue)
    GPIO15 -->|SDA| TOF
    GPIO15 -->|SDA| LIGHT
    GPIO15 -->|SDA| OLED
    GPIO14 -->|SCL| TOF
    GPIO14 -->|SCL| LIGHT
    GPIO14 -->|SCL| OLED
    linkStyle 12,13,14,15,16,17 stroke:#0000ff,stroke-width:2px;

    %% Control & Input Lines (Green/Purple)
    GPIO13 -->|Controllo| IN1
    GPIO2 -->|Controllo| IN2
    GPIO12 -->|Lettura| BTN
    linkStyle 18,19 stroke:#00aa00,stroke-width:2px;
    linkStyle 20 stroke:#8a2be2,stroke-width:2px;

    %% Styles
    classDef power fill:#ffcccc,stroke:#ff0000,stroke-width:1px;
    classDef power33 fill:#ffe6cc,stroke:#ffa500,stroke-width:1px;
    classDef gnd fill:#e1e1e1,stroke:#555555,stroke-width:1px;
    classDef i2c fill:#cce6ff,stroke:#0000ff,stroke-width:1px;
    classDef i2c_dev fill:#e6f2ff,stroke:#0000ff,stroke-width:1px;
    classDef output fill:#ccffcc,stroke:#00aa00,stroke-width:1px;
    classDef input fill:#f2ccff,stroke:#8a2be2,stroke-width:1px;
    classDef input_dev fill:#f9e6ff,stroke:#8a2be2,stroke-width:1px;
```

---

## 💡 Note di Installazione e Troubleshooting
1.  **Cavi I2C Corti**: Mantenere i cavi che collegano i sensori di distanza, di luce e il display OLED al bus I2C il più corti possibile (massimo 15-20 cm) per evitare disturbi elettromagnetici o perdite di segnale. Se si necessita di tratte più lunghe, utilizzare cavi schermati o ridurre la frequenza del bus I2C.
2.  **Saldature Pulite**: La scheda ESP32-CAM non dispone di pin header pre-saldati in molti kit. Assicurarsi di effettuare saldature solide per scongiurare falsi contatti durante le vibrazioni causate dall'apertura del cancello.
3.  **Optoisolamento Efficace**: Rimuovere il jumper sul modulo relè è fondamentale. Senza questa rimozione, i rumori elettrici dei relè possono causare il crash improvviso dell'ESP32-CAM o interferire con la fotocamera OV2640.
