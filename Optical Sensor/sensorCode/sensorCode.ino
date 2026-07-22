#include <Wire.h>
#include "Adafruit_TCS34725.h"

#define TCA_ADDR 0x70

#define LED1 2   // Channel 0
#define LED2 3   // Channel 2
#define LED3 6   // Channel 4
#define LED4 4   // Channel 5
#define LED5 5   // Channel 6

// --- Configuration ---
const uint8_t NUM_SENSORS = 5;
// Define the multiplexer channels your 5 sensors are plugged into
const uint8_t sensorChannels[NUM_SENSORS] = {0, 2, 4, 5, 6}; 

// State Tracking
bool sensorActive[NUM_SENSORS] = {false};
bool isRecording[NUM_SENSORS] = {false}; // Tracks if Python told this sensor to record

// Independent Timing
unsigned long lastReadTime[NUM_SENSORS] = {0};
const unsigned long interval = 5000; // 5 seconds

// Use one sensor object (we switch channels instead)
Adafruit_TCS34725 tcs = Adafruit_TCS34725(
  TCS34725_INTEGRATIONTIME_50MS,
  TCS34725_GAIN_4X
);

// Select multiplexer channel
void tcaSelect(uint8_t channel) {
  Wire.beginTransmission(TCA_ADDR);
  Wire.write(1 << channel);
  Wire.endTransmission();
}

// Helper to handle LEDs cleanly
void setLED(uint8_t channel, bool state) {
  int pin = -1;
  if (channel == 0) pin = LED1;
  else if (channel == 2) pin = LED2;
  else if (channel == 4) pin = LED3;
  else if (channel == 5) pin = LED4;
  else if (channel == 6) pin = LED5;
  
  if (pin != -1) {
    digitalWrite(pin, state ? HIGH : LOW);
  }
}

// Update recording state from incoming Serial commands
void setRecordingState(int channel, bool state) {
  for (int i = 0; i < NUM_SENSORS; i++) {
    if (sensorChannels[i] == channel) {
      isRecording[i] = state;
      if (state) {
        // If turned ON, force an immediate read by expiring the timer
        lastReadTime[i] = millis() - interval;
      } else {
        // Guarantee LED is forced off when stopped
        setLED(channel, false); 
      }
      break;
    }
  }
}

// Read and average 10 samples
void readSensor(uint8_t channel,
                uint16_t &r_avg,
                uint16_t &g_avg,
                uint16_t &b_avg,
                uint16_t &c_avg) {

  uint32_t r_sum = 0;
  uint32_t g_sum = 0;
  uint32_t b_sum = 0;
  uint32_t c_sum = 0;

  tcaSelect(channel);
  setLED(channel, true); // Turn ON LED before reading

  // Wait slightly longer than one integration cycle (50ms) so the 
  // first reading isn't dark while the sensor adjusts to the new light
  delay(60); 

  for (int i = 0; i < 10; i++) {
    uint16_t r, g, b, c;
    tcs.getRawData(&r, &g, &b, &c);

    r_sum += r;
    g_sum += g;
    b_sum += b;
    c_sum += c;

    delay(50); // match integration time
  }

  setLED(channel, false); // Turn OFF LED after all 10 samples are complete

  r_avg = r_sum / 10;
  g_avg = g_sum / 10;
  b_avg = b_sum / 10;
  c_avg = c_sum / 10;
}

void setup() {
  Serial.begin(9600);
  Wire.begin();

  Serial.println("Initializing sensors...");

  pinMode(LED1, OUTPUT);
  pinMode(LED2, OUTPUT);
  pinMode(LED3, OUTPUT);
  pinMode(LED4, OUTPUT);
  pinMode(LED5, OUTPUT);

  // Guarantee all are OFF on startup
  setLED(0, false);
  setLED(2, false);
  setLED(4, false);
  setLED(5, false);
  setLED(6, false);

  // Loop through and attempt to initialize all configured sensors
  for (int i = 0; i < NUM_SENSORS; i++) {
    tcaSelect(sensorChannels[i]);
    
    if (tcs.begin()) {
      Serial.print("Sensor found on channel ");
      Serial.println(sensorChannels[i]);
      sensorActive[i] = true;
    } else {
      Serial.print("WARNING: Sensor missing on channel ");
      Serial.println(sensorChannels[i]);
      sensorActive[i] = false;
    }
  }
}

void loop() {
  unsigned long currentTime = millis();

  // 1. Listen for Python Commands
  if (Serial.available() > 0) {
    String command = Serial.readStringUntil('\n');
    command.trim(); // Remove carriage returns/whitespace

    if (command.startsWith("ON,")) {
      int ch = command.substring(3).toInt();
      setRecordingState(ch, true);
    } 
    else if (command.startsWith("OFF,")) {
      int ch = command.substring(4).toInt();
      setRecordingState(ch, false);
    }
  }

  // 2. Independently process active sensors
  for (int i = 0; i < NUM_SENSORS; i++) {
    // Only attempt to read if successfully initialized AND told to record by Python
    if (sensorActive[i] && isRecording[i]) {
      
      // Check this specific sensor's independent timer
      if (currentTime - lastReadTime[i] >= interval) {
        lastReadTime[i] = currentTime;

        uint16_t r = 0, g = 0, b = 0, c = 0;
        readSensor(sensorChannels[i], r, g, b, c);

        // Print to Python
        Serial.print(sensorChannels[i]); 
        Serial.print(",");
        Serial.print(r);
        Serial.print(",");
        Serial.print(g);
        Serial.print(",");
        Serial.println(b);
      }
    }
  }
}