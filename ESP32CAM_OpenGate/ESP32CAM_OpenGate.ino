#include <esp_wifi.h>
#include <WiFi.h>
#include <HTTPClient.h>
#include <Wire.h>
#include "esp_camera.h"
#include <VL53L1X.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SH110X.h>
#include <WiFiManager.h>
#include <Preferences.h>

#define SCREEN_WIDTH 128
#define SCREEN_HEIGHT 64
#define OLED_RESET -1  // Usiamo -1 perché l'OLED condivide il reset della scheda

// Creiamo l'oggetto display associandolo al bus Wire (I2C)
Adafruit_SH1106G display(SCREEN_WIDTH, SCREEN_HEIGHT, &Wire, OLED_RESET);

#include "config.h"

// ========= CAMERA PINS (AI THINKER) =========
#define PWDN_GPIO_NUM 32
#define RESET_GPIO_NUM -1
#define XCLK_GPIO_NUM 0
#define SIOD_GPIO_NUM 26
#define SIOC_GPIO_NUM 27
#define Y9_GPIO_NUM 35
#define Y8_GPIO_NUM 34
#define Y7_GPIO_NUM 39
#define Y6_GPIO_NUM 36
#define Y5_GPIO_NUM 21
#define Y4_GPIO_NUM 19
#define Y3_GPIO_NUM 18
#define Y2_GPIO_NUM 5
#define VSYNC_GPIO_NUM 25
#define HREF_GPIO_NUM 23
#define PCLK_GPIO_NUM 22

// ========= SENSOR TYPE ENUM =========
enum SensorKind {
  SENSOR_NONE = 0,
  SENSOR_VL53L0X,
  SENSOR_VL53L1X
};

SensorKind activeSensor = SENSOR_NONE;

// Pololu VL53L1X
VL53L1X vl53l1;

#include <BH1750.h>

BH1750 lightMeter;
bool hasLightSensor = false;    // Flag di presenza: parte da 'false'
const int DARK_THRESHOLD = 50;  // Soglia Lux
bool hasDisplay = false;

// ========= FSM STATES =========
enum VehicleState {
  STATE_IDLE = 0,
  STATE_PRESENT,
  STATE_TRANSIT,
  STATE_CLOSING
};

VehicleState currentState = STATE_IDLE;

// ========= RISPOSTE DEL BACKEND =========
enum AuthResult {
  RESULT_ERROR = 0,  // Errore di rete o server offline
  RESULT_NO_PLATE,   // Targa NON rilevata nell'immagine
  RESULT_DENIED,     // Targa rilevata ma NON autorizzata
  RESULT_AUTHORIZED  // Targa rilevata ed autorizzata
};

// Variabili globali per WiFiManager e Memoria
Preferences preferences;
String serverUrl = "http://192.168.68.120:8080/api/v1/opengate/upload";
bool shouldSaveConfig = false;

// VARIABILE AGGIUNTA PER LO STATO SERVER SUL DISPLAY
String lastServerStatus = "Srv: In attesa";

// Callback chiamata da WiFiManager se l'utente salva le impostazioni
void saveConfigCallback() {
  shouldSaveConfig = true;
}

// ========= TIMERS =========
unsigned long lastCapture = 0;       // ultimo scatto foto
unsigned long closingStartTime = 0;  // inizio stato CLOSING

// Variabili per gestione non bloccante
unsigned long gateTimerStart = 0;  // Timer per apertura cancello
bool isGateActive = false;         // Flag per sapere se stiamo contando il tempo
unsigned long lastWifiCheck = 0;   // Timer per controllo WiFi

// Variabili per Tasto Reset
unsigned long buttonPressTime = 0;
bool buttonIsPressed = false;
const unsigned long RESET_HOLD_TIME = 5000;  // 5 secondi di pressione continua

// ========= HELPER: LOG =========
void logMsg(const String &msg) {
  if (DEBUG_MODE) {
    Serial.println(msg);
  }
}

// ========= HELPER: DISPLAY AGGIORNATO (SH1106) ========= 
void updateDisplay(String riga1, String riga2, long rssi = 1) { 
  if (!hasDisplay) return; 
  display.clearDisplay(); 
  display.setTextSize(1);               
  // --- MODIFICA SH1106: Costante colore corretta ---
  display.setTextColor(SH110X_WHITE);  

  display.setCursor(0, 0);  
  display.println(riga1);

  display.setCursor(0, 16);  
  display.println(riga2);

  if (rssi <= 0) {
      int x = 112; 
      int y = 8;   
      int bars = 0;
      
      if (rssi > -60) bars = 4;
      else if (rssi > -70) bars = 3;
      else if (rssi > -80) bars = 2;
      else if (rssi > -90) bars = 1;

      for (int i = 0; i < 4; i++) {
          int h = (i + 1) * 2; 
          if (i < bars) {
              display.fillRect(x + (i * 4), y - h, 3, h, SH110X_WHITE); 
          } else {
              display.drawRect(x + (i * 4), y - h, 3, h, SH110X_WHITE); 
          }
      }
  }

  display.display();  
}

// ========= HELPER: FLASH LED =========
void flashOn() {
  digitalWrite(LED_FLASH, HIGH);
}

void flashOff() {
  digitalWrite(LED_FLASH, LOW);
}

void flashBlink(int times, int onMs, int offMs) {
  for (int i = 0; i < times; i++) {
    flashOn();
    delay(onMs);
    flashOff();
    delay(offMs);
  }
}

// ========= CAMERA INIT =========
void initCamera() {
  camera_config_t config;
  config.ledc_channel = LEDC_CHANNEL_1;
  config.ledc_timer = LEDC_TIMER_1;
  config.pin_d0 = Y2_GPIO_NUM;
  config.pin_d1 = Y3_GPIO_NUM;
  config.pin_d2 = Y4_GPIO_NUM;
  config.pin_d3 = Y5_GPIO_NUM;
  config.pin_d4 = Y6_GPIO_NUM;
  config.pin_d5 = Y7_GPIO_NUM;
  config.pin_d6 = Y8_GPIO_NUM;
  config.pin_d7 = Y9_GPIO_NUM;
  config.pin_xclk = XCLK_GPIO_NUM;
  config.pin_pclk = PCLK_GPIO_NUM;
  config.pin_vsync = VSYNC_GPIO_NUM;
  config.pin_href = HREF_GPIO_NUM;
  config.pin_sscb_sda = SIOD_GPIO_NUM;
  config.pin_sscb_scl = SIOC_GPIO_NUM;
  config.pin_pwdn = PWDN_GPIO_NUM;
  config.pin_reset = RESET_GPIO_NUM;
  config.xclk_freq_hz = 20000000;
  config.pixel_format = PIXFORMAT_JPEG;
  config.frame_size = FRAMESIZE_VGA;
  config.jpeg_quality = 10;
  config.fb_count = 1;

  if (esp_camera_init(&config) != ESP_OK) {
    logMsg("❌ Errore inizializzazione camera");
  } else {
    logMsg("📷 Camera pronta");
  }
}

// ========= INVIO IMMAGINE AL BACKEND =========
AuthResult sendImageAndHandleResponse(int distance, String &extraMsgOut) {
  if (WiFi.status() != WL_CONNECTED) {
    logMsg("⚠️ WiFi non connesso");
    extraMsgOut = "NO WIFI";
    return RESULT_ERROR;
  }

  camera_fb_t *fb = esp_camera_fb_get();
  if (!fb) return RESULT_ERROR;

  HTTPClient http;
  String url = serverUrl + "?device_id=" + DEVICE_ID + "&distance=" + String(distance);

  http.begin(url);
  http.addHeader("Content-Type", "image/jpeg");

  flashBlink(1, 60, 0);  // Blink rapido scatto

  int code = http.POST(fb->buf, fb->len);
  String resp = http.getString();
  esp_camera_fb_return(fb);

  logMsg("Backend HTTP code: " + String(code));
  logMsg("Resp: " + resp);

  AuthResult finalResult = RESULT_ERROR;
  extraMsgOut = "ERR " + String(code);

  if (code == 200) {
    lastServerStatus = "Srv: OK (200)";

    // Analizziamo la risposta del server (es. JSON grezzo)
    bool plateFound = (resp.indexOf("\"plate_detected\":true") >= 0 || resp.indexOf("\"plate_detected\": true") >= 0);
    bool isAuth = (resp.indexOf("\"authorized\":true") >= 0 || resp.indexOf("\"authorized\": true") >= 0);

    if (!plateFound) {
      finalResult = RESULT_NO_PLATE;
      extraMsgOut = "NO PLATE";
      logMsg("🟡 TARGA NON RILEVATA");
    } else if (plateFound && !isAuth) {
      finalResult = RESULT_DENIED;
      extraMsgOut = "DENY";
      logMsg("🔴 TARGA RILEVATA MA ACCESSO NEGATO");
    } else if (plateFound && isAuth) {
      finalResult = RESULT_AUTHORIZED;
      extraMsgOut = "AUTH";
      logMsg("🟢 TARGA RILEVATA E ACCESSO AUTORIZZATO");
    }
  } else {
    lastServerStatus = "Srv: ERR(" + String(code) + ")";
  }

  http.end();
  return finalResult;
}

// ========= I2C DIAGNOSTICS & INIT =========
void scanAndInitI2CDevices() {
  logMsg("📡 Inizializzazione bus I2C...");
  Wire.begin(SDA_PIN, SCL_PIN);
  delay(100);

  logMsg("🔍 Scansione bus I2C per rilevare i dispositivi...");
  bool foundBH1750 = false;
  bool foundVL53L1X = false;
  bool foundOLED = false;

  for (byte address = 1; address < 127; address++) {
    Wire.beginTransmission(address);
    byte error = Wire.endTransmission();
    if (error == 0) {
      logMsg("📍 Dispositivo I2C rilevato all'indirizzo 0x" + String(address, HEX));
      if (address == 0x23) foundBH1750 = true;
      else if (address == 0x29) foundVL53L1X = true;
      else if (address == 0x3C) foundOLED = true;
    }
  }

  if (foundOLED) {
    // --- MODIFICA SH1106: Inizializzazione corretta per SH1106 ---
    if (display.begin(0x3C, true)) { 
      hasDisplay = true; 
      logMsg("✅ Display OLED inizializzato"); 
      display.clearDisplay(); 
      display.setTextSize(1); 
      display.setTextColor(SH110X_WHITE); 
      display.setCursor(0, 0); 
      display.println("OpenGate v5.3"); 
      display.setCursor(0, 16); 
      display.println("Diagnostica I2C..."); 
      display.display(); 
    } else { 
      hasDisplay = false; 
      logMsg("❌ Errore OLED"); 
    } 
  } else {
    hasDisplay = false;
  }

  if (foundBH1750) {
    if (lightMeter.begin(BH1750::CONTINUOUS_HIGH_RES_MODE)) {
      hasLightSensor = true;
      logMsg("✅ BH1750 funzionante");
    } else {
      hasLightSensor = false;
    }
  } else {
    hasLightSensor = false;
  }

  if (foundVL53L1X) {
    vl53l1.setTimeout(100);
    if (vl53l1.init()) {
      vl53l1.setDistanceMode(VL53L1X::Long);
      vl53l1.setMeasurementTimingBudget(50000);
      vl53l1.startContinuous(50);
      activeSensor = SENSOR_VL53L1X;
      logMsg("✅ VL53L1X funzionante");
    } else {
      activeSensor = SENSOR_NONE;
    }
  } else {
    activeSensor = SENSOR_NONE;
  }

  if (hasDisplay) {
    delay(1000);
    display.clearDisplay();
    display.setCursor(0, 0);
    display.print("I2C: ");
    display.print(hasDisplay ? "OLED:OK " : "OLED:NO ");
    display.print(hasLightSensor ? "LUX:OK" : "LUX:NO");
    display.setCursor(0, 16);
    display.print("DIST: ");
    display.print((activeSensor == SENSOR_VL53L1X) ? "VL53L1X:OK" : "VL53L1X:NO");
    display.display();
    delay(2500);
  }
}


// ========= DISPLAY ACTIVE CONFIGURATION =========
void printActiveConfiguration() {
  logMsg("\n================ CONFIGURAZIONE ATTIVA ================");
  logMsg("Device ID:        " + DEVICE_ID);
  logMsg("Server URL:       " + serverUrl);
  logMsg("WiFi SSID:        " + WiFi.SSID());
  logMsg("WiFi IP:          " + WiFi.localIP().toString());
  logMsg("Sensore Dist.:    " + String(activeSensor == SENSOR_VL53L1X ? "VL53L1X (Attivo)" : "Nessuno"));
  logMsg("=======================================================\n");

  if (hasDisplay) {
    display.clearDisplay();
    display.setTextSize(1);
    display.setTextColor(SH110X_WHITE);
    display.setCursor(0, 0);
    display.println("CONNESSO A:");
    display.setCursor(0, 16);
    display.println(WiFi.SSID());
    display.display();
    delay(2000);
  }
}

// ========= SENSOR INIT =========
void initDistanceSensor() {
  logMsg("📡 Inizializzazione bus I2C e sensore...");

  // ⚠️ Questa riga mancava! Senza questa, il display e il sensore non comunicano
  Wire.begin(SDA_PIN, SCL_PIN);

  // --- INIZIALIZZAZIONE BH1750 ---
  if (lightMeter.begin(BH1750::CONTINUOUS_HIGH_RES_MODE)) {
    hasLightSensor = true;
    logMsg("☀️ Sensore di luce BH1750 trovato e attivo!");
  } else {
    hasLightSensor = false;
    logMsg("⚠️ Sensore BH1750 NON trovato. Il flash sarà sempre attivo di default.");
  }

  if (SENSOR_TYPE == "VL53L1X" || SENSOR_TYPE == "AUTO") {
    vl53l1.setTimeout(100);
    if (vl53l1.init()) {
      vl53l1.setDistanceMode(VL53L1X::Long);
      vl53l1.setMeasurementTimingBudget(50000);  // 50 ms
      vl53l1.startContinuous(50);                // misura continua ogni 50 ms
      activeSensor = SENSOR_VL53L1X;
      logMsg("✅ VL53L1X (Pololu) attivo");
      return;
    } else {
      logMsg("❌ VL53L1X non rilevato");
    }
  }
  activeSensor = SENSOR_NONE;
  logMsg("❌ Nessun sensore distanza rilevato, userò distanza=999");
}

// ========= TEST HARDWARE VISIVO =========
void runVisualHardwareTest() {
  flashBlink(5, 50, 50);
  delay(1000);

  digitalWrite(RELAY_LIGHT, LOW);  // Acceso
  delay(2000);
  digitalWrite(RELAY_LIGHT, HIGH);  // Spento
  delay(1000);

  for (int i = 0; i < 3; i++) {
    digitalWrite(RELAY_GATE, LOW);  // Eccita relè
    delay(500);
    digitalWrite(RELAY_GATE, HIGH);  // Rilascia relè
    delay(500);
  }
  delay(1000);

  initDistanceSensor();
  int dist = 999;
  if (activeSensor == SENSOR_VL53L1X) {
    dist = vl53l1.read() / 10;
  } else {
  }

  if (dist > 0 && dist < 900) {
    flashBlink(1, 1000, 500);  // 1 lampo lungo
  } else {
    flashBlink(3, 100, 100);  // 3 lampi rapidissimi
  }

  flashBlink(5, 50, 50);

  while (true) {
    delay(100);
  }
}

// ========= WIFI INIT =========
// ========= WIFI & WIFIMANAGER INIT =========
void initWiFi() {
  logMsg("🌐 Avvio WiFiManager...");

  // 1. Inizializza la memoria interna e carica l'URL salvato in precedenza (se esiste)
  preferences.begin("opengate", false);
  serverUrl = preferences.getString("server_url", serverUrl);

  WiFiManager wm;

  // Imposta la callback per sapere se dobbiamo salvare nuovi dati
  wm.setSaveConfigCallback(saveConfigCallback);

  // 2. Crea il campo di testo personalizzato per l'URL nella pagina web
  // (ID HTML, Etichetta, Valore di default, Lunghezza massima)
  WiFiManagerParameter custom_server_url("server", "URL Backend Server", serverUrl.c_str(), 100);
  wm.addParameter(&custom_server_url);

  // (Opzionale) Timeout: se non si configura entro 3 minuti, prosegue offline
  // wm.setConfigPortalTimeout(180);

  // 3. Avvia l'hotspot se non c'è WiFi salvato, altrimenti si connette al WiFi noto
  if (!wm.autoConnect("OpenGate_Setup")) {
    logMsg("❌ Connessione fallita o timeout (modalità offline)");
  } else {
    logMsg("✅ WiFi connesso! IP: " + WiFi.localIP().toString());
  }

  // 4. Se l'utente ha salvato i dati dal portale web, salviamo il nuovo URL in memoria
  if (shouldSaveConfig) {
    serverUrl = custom_server_url.getValue();
    preferences.putString("server_url", serverUrl);
    logMsg("💾 Nuovo URL salvato in memoria: " + serverUrl);
  }

  // Chiudiamo l'accesso alla memoria
  preferences.end();
}

// ========= GET DISTANCE (cm) =========
int getDistance() {
  if (activeSensor == SENSOR_VL53L1X) {
    uint16_t dist = vl53l1.read();  // mm
    if (vl53l1.timeoutOccurred()) {
      return 999;
    }
    if (dist > 0) {
      return dist / 10;  // mm → cm
    }
    return 999;
  }
  return 999;
}

// ========= SETUP =========
void setup() {
  Serial.begin(115200);
  delay(500);
  logMsg("==== OpenGate ESP32-CAM v5.3 ====");

  pinMode(PIN_TEST, INPUT_PULLUP);
  pinMode(RELAY_GATE, OUTPUT);
  pinMode(RELAY_LIGHT, OUTPUT);
  pinMode(LED_FLASH, OUTPUT);

  digitalWrite(RELAY_GATE, HIGH);
  digitalWrite(RELAY_LIGHT, HIGH);
  flashOff();

  if (digitalRead(PIN_TEST) == LOW) {
    logMsg("⚙️ MODALITÀ TEST HARDWARE ATTIVATA!");
    runVisualHardwareTest();
  }

  initDistanceSensor();

  // --- AVVIO DISPLAY OLED ---
  if (!display.begin(0x3C, true)) {
    logMsg("❌ Impossibile trovare il display OLED");
  } else {
    logMsg("✅ Display OLED pronto");
    updateDisplay("OpenGate", "Avvio in corso...");
    delay(1000);
  }

  initWiFi();
  initCamera();

  currentState = STATE_IDLE;
  logMsg("Stato iniziale: IDLE");
}

// ========= LOOP / FSM =========
void loop() {
  unsigned long now = millis();
  int distance = getDistance();

  // ==========================================
  // CONTROLLO TASTO RESET (FACTORY RESET)
  // ==========================================
  if (digitalRead(PIN_TEST) == LOW) {
    if (!buttonIsPressed) {
      // È stato appena premuto
      buttonIsPressed = true;
      buttonPressTime = now;
      logMsg("🔘 Pulsante premuto... tieni premuto 5 secondi per resettare.");
    } else {
      // È ancora premuto, controllo se sono passati 5 secondi
      if (now - buttonPressTime >= RESET_HOLD_TIME) {
        logMsg("⚠️ RESET DI FABBRICA IN CORSO...");
        updateDisplay("RESET WIFI", "Cancellazione...");  // Se hai l'OLED
        flashBlink(10, 50, 50);                           // Avviso visivo rapido col flash

        // 1. Cancella le preferenze personalizzate (l'URL del server)
        preferences.begin("opengate", false);
        preferences.clear();
        preferences.end();

        // 2. Cancella le reti WiFi salvate
        WiFiManager wm;
        wm.resetSettings();

        logMsg("✅ Reset completato. Riavvio in 2 secondi...");
        delay(2000);
        ESP.restart();  // Riavvia brutalmente la scheda
      }
    }
  } else {
    // Il pulsante non è premuto
    if (buttonIsPressed) {
      buttonIsPressed = false;  // Resetta lo stato se lo rilasci prima dei 5 secondi
      logMsg("🔘 Pulsante rilasciato (Reset annullato).");
    }
  }

  // Controllo WiFi periodico
  if (WiFi.status() != WL_CONNECTED && (now - lastWifiCheck > 30000)) {
    lastWifiCheck = now;
    logMsg("🔄 WiFi perso, tentativo riconnessione...");
    WiFi.reconnect();
  }

  switch (currentState) {
    case STATE_IDLE:
      flashOff();
      digitalWrite(RELAY_LIGHT, HIGH);

      if (distance > 0 && distance <= DIST_THRESHOLD) {
        logMsg("→ VEICOLO RILEVATO");
        currentState = STATE_PRESENT;
      }
      break;

    case STATE_PRESENT:
      digitalWrite(RELAY_LIGHT, LOW);  // Semaforo Rosso

      if (distance > EXIT_THRESHOLD) {
        logMsg("Veicolo uscito prima dello scatto");
        currentState = STATE_IDLE;
        break;
      }

      if (now - lastCapture > (unsigned long)MIN_INTERVAL) {
        lastCapture = now;

        bool needsFlash = true;  // Comportamento di default (sicurezza)

        // Controllo della luce SOLO se il sensore è fisicamente presente e funzionante
        if (hasLightSensor) {
          float lux = lightMeter.readLightLevel();
          logMsg("📸 Analisi... (Luce misurata: " + String(lux) + " lx)");
          needsFlash = (lux < DARK_THRESHOLD);
        } else {
          logMsg("📸 Analisi... (Sensore luce assente, forzo uso del flash)");
        }

        // Attivazione eventuale del flash
        if (needsFlash) {
          flashOn();
          delay(100);  // Tempo al sensore camera per adattarsi alla luce
        }

        String extraMsg;
        AuthResult result = sendImageAndHandleResponse(distance, extraMsg);

        // 3. Spegniamo subito il flash se lo avevamo acceso
        if (needsFlash) {
          flashOff();
        }

        if (result == RESULT_AUTHORIZED) {
          logMsg("✅ AUTORIZZATO -> Apro Cancello");
          gateTimerStart = millis();
          digitalWrite(RELAY_GATE, LOW);  // Attiva relè cancello
          currentState = STATE_TRANSIT;
        } else if (result == RESULT_DENIED) {
          logMsg("⛔ NEGATO -> Targa non autorizzata. Passaggio a Closing.");
          flashBlink(3, 150, 150);  // 3 lampeggi di rifiuto
          closingStartTime = millis();
          currentState = STATE_CLOSING;
        } else if (result == RESULT_NO_PLATE) {
          logMsg("⚠️ TARGA NON RILEVATA -> Riprovo al prossimo ciclo");
          flashBlink(2, 50, 50);  // 2 lampeggi rapidissimi di avviso
          // Non cambiamo stato! Rimaniamo in STATE_PRESENT.
          // Appena passa il tempo MIN_INTERVAL, scatterà un'altra foto.
        } else {
          logMsg("❌ ERRORE SERVER -> Closing preventivo");
          closingStartTime = millis();
          currentState = STATE_CLOSING;
        }
      }
      break;

    case STATE_TRANSIT:
      digitalWrite(RELAY_LIGHT, HIGH);

      if ((now / 250) % 2 == 0) flashOn();
      else flashOff();

      if (now - gateTimerStart >= OPEN_GATE_TIME) {
        digitalWrite(RELAY_GATE, HIGH);
        flashOff();

        logMsg("Cancello azionato. Passaggio a CLOSING.");
        closingStartTime = millis();
        currentState = STATE_CLOSING;
      }
      break;

    case STATE_CLOSING:
      flashOff();
      digitalWrite(RELAY_LIGHT, HIGH);

      if (distance <= DIST_THRESHOLD) {
        closingStartTime = now;
      }

      unsigned long waitTime = (unsigned long)DETECTION_DELAY * 1000UL;
      if (now - closingStartTime >= waitTime) {
        logMsg("Area libera -> IDLE");
        currentState = STATE_IDLE;
      }
      break;
  }

  // Debug periodico (Seriale + OLED)
  static unsigned long lastDebug = 0;
  if (now - lastDebug > 1000) {
    lastDebug = now;

    if (DEBUG_MODE) {
      Serial.printf("State: %d | Dist: %d cm | Heap: %d \n", currentState, distance, ESP.getFreeHeap());
    }

    String statoStr = "IDLE";
    if (currentState == STATE_PRESENT) statoStr = "PRESENT";
    else if (currentState == STATE_TRANSIT) statoStr = "TRANSIT";
    else if (currentState == STATE_CLOSING) statoStr = "CLOSING";

    updateDisplay("Stato: " + statoStr, "Dist: " + String(distance) + " cm");
  }

  delay(20);
}