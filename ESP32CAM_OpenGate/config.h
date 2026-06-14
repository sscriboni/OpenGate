#ifndef CONFIG_H
#define CONFIG_H

// ========= PIN ASSIGNMENT (ESP32-CAM Senza SD) =========
#define SDA_PIN      15      // I2C SDA per sensore laser,SSD1306,
#define SCL_PIN      14      // I2C SCL per sensore laser

#define RELAY_GATE   13      // Relè cancello (Sicuro)
#define RELAY_LIGHT  2       // Relè semaforo (Sicuro)
#define LED_FLASH    4       // LED flash a bordo della scheda

#define PIN_TEST     12      // Pin da ponticellare a GND per il test hardware

// ========= WIFI & BACKEND =========
// const char* WIFI_SSID     = "Google 1";
// const char* WIFI_PASSWORD = "Clorio24";

const String DEVICE_ID    = "ESP32CAM_GATE_01";
// const String SERVER_URL   = "http://192.168.1.119:8080/api/v1/opengate/upload";

// ========= DISTANZE E TEMPI =========
const int DIST_THRESHOLD   = 100;   // soglia ingresso veicolo (cm)
const int EXIT_THRESHOLD   = 130;   // soglia uscita veicolo (cm)
const int MIN_INTERVAL     = 8000;  // ms minimo tra gli scatti
const int OPEN_GATE_TIME   = 2000;  // ms durata attivazione cancello
const int DETECTION_DELAY  = 20;    // secondi di attesa area libera

// ========= SENSOR & DEBUG =========
const String SENSOR_TYPE   = "VL53L1X"; // Forziamo il Pololu per stabilità
const bool DEBUG_MODE      = true;

#endif

/*
Ecco l'elenco completo e definitivo dei pin esposti sulla classica scheda ESP32-CAM (modello AI-Thinker). 

Visto che la fotocamera e la MicroSD "mangiano" quasi tutte le risorse del processore, classifico i pin in tre categorie: **Verdi** (Sicuri), **Gialli** (Con limitazioni) e **Rossi** (Da evitare assolutamente).

---

### 🟢 PIN VERDI: Liberi e Sicuri (Se NON usi la MicroSD)
Visto che nel tuo progetto abbiamo saggiamente deciso di disattivare la scheda SD, questi pin sono a tua completa disposizione per sensori, I2C, relè o pulsanti.

* **GPIO 13:** Completamente libero e sicuro sia all'avvio che durante l'uso. (Noi lo usiamo per il `RELAY_GATE`).
* **GPIO 14:** Completamente libero. Ottimo per segnali veloci come il clock dell'I2C (SCL).
* **GPIO 15:** Completamente libero, ma attenzione: ha una resistenza di pull-up interna all'avvio che lo porta a stato ALTO (`HIGH`) per un istante. (Perfetto per l'I2C SDA).

### 🟡 PIN GIALLI: Usabili, ma con molta attenzione
Questi pin possono essere usati, ma hanno delle "doppie funzioni" fisiche sulla scheda che devi conoscere per evitare malfunzionamenti.

* **GPIO 2:** È uno *Strapping Pin*. Deve rimanere "fluttuante" o `LOW` al momento di dare corrente alla scheda, altrimenti non si avvia. Noi lo stiamo usando per il `RELAY_LIGHT` perché il modulo relè in genere non gli inietta corrente fastidiosa all'avvio.
* **GPIO 4:** È collegato fisicamente al grosso **LED Flash** bianco sulla scheda. Puoi usarlo come Output, ma ogni volta che gli manderai corrente (`HIGH`), il flash si accenderà a palla. Come Input non è affidabile.
* **GPIO 1 (U0T) e GPIO 3 (U0R):** Sono i pin TX e RX. Servono per programmare la scheda e per leggere il Monitor Seriale. Puoi teoricamente usarli per altri sensori, ma perderesti la possibilità di leggere i log (e nel tuo caso i log sono vitali!).
* **GPIO 33 (Interno):** Non ha un buco sulla basetta, ma è collegato al **piccolo LED rosso** sul retro della scheda. Puoi usarlo nel codice (`pinMode(33, OUTPUT)`) per fargli fare dei piccoli lampeggi di stato.

### 🔴 PIN ROSSI: Proibiti o Pericolosi
Non usare questi pin per collegare sensori o relè, altrimenti la scheda andrà in crash o non si accenderà.

* **GPIO 12:** Il più pericoloso di tutti (*Strapping Pin* critico). Se quando dai corrente questo pin riceve anche solo un po' di voltaggio (es. da una resistenza del relè o da un sensore), l'ESP32 cambia il voltaggio della sua memoria interna e **non si avvia** (errore *flash read err*). Noi lo usiamo come `PIN_TEST` proprio perché tu lo ponticelli a mano *solo dopo* che la scheda si è già accesa.
* **GPIO 16:** Sulla ESP32-CAM questo pin è cablato internamente alla **PSRAM** (la memoria RAM aggiuntiva di 4MB). Senza PSRAM, la fotocamera non ha spazio per processare le immagini in JPG. Se provi a usarlo, la telecamera smetterà di funzionare.
* **GPIO 0:** Fornisce il segnale di Clock (il "battito cardiaco" a 20MHz) alla fotocamera. Inoltre, se è collegato a massa all'avvio, mette la scheda in modalità programmazione. Intoccabile.

### ⚡ PIN DI ALIMENTAZIONE
* **5V:** Ingresso principale. Qui devi fornire 5 Volt e **almeno 2 Ampere** per non far riavviare la scheda quando scatta la foto.
* **3.3V:** È un pin di *uscita*. Puoi prelevare pochissima corrente (massimo 100-150mA) per alimentare piccoli sensori come il tuo VL53L1X. Non usarlo MAI per alimentare relè o motori.
* **GND (Massa):** Ce ne sono tre, sono tutti collegati insieme e puoi usare quello che ti torna più comodo.

*/