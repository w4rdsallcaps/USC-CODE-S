// ==========================================================================
// CpE 3102 – Feedback and Control Systems | Final Project
// Team Apex – Second-Order System Step Response (Arduino Uno)
//
// Target system:  G(s) = wn^2 / (s^2 + 2*zeta*wn*s + wn^2)
//                 zeta = 0.7, wn = 12 rad/s  ->  G(s) = 144 / (s^2 + 16.8s + 144)
// Circuit:        Unity-gain Sallen-Key low-pass (LM358)
//                 R1 = R2 = 10k (divider), R3 = 150k, R4 = 100k, C1 = 1uF, C2 = 470nF
//
// Pin mapping:
//   D8   -> top of R1 (10k)              : step input (0 -> 5 V)
//   A0   <- LM358 pin 1 (buffer output)  : measured input  u(t)
//   A1   <- LM358 pin 7 (filter output)  : measured output y(t)
//   5V   -> LM358 pin 8
//   GND  -> LM358 pin 4, bottom of R2, bottom of C2
//
// Output: CSV text over Serial at 250000 baud, as whole numbers (fast to print):
//   Time_us,Input_raw,Output_raw  (t = 0 is the exact moment of the step,
//   raw = ADC counts 0-1023; MATLAB converts to volts)
// Lines starting with '#' are notes and are skipped by the MATLAB script.
//
// Expected: u ~ 2.5 V, y peaks ~ 2.62 V at t ~ 0.37 s, settles ~ 2.5 V by ~0.5 s
// ==========================================================================

const int STEP_PIN    = 8;
const int ADC_IN_PIN  = A0;
const int ADC_OUT_PIN = A1;

const unsigned long TS_US     = 2000;   // 2 ms sampling period -> 500 Hz
const int PRE_SAMPLES         = 50;     // 0.1 s baseline before the step
const int POST_SAMPLES        = 700;    // 1.4 s after the step
const int ADC_AVG             = 2;      // readings averaged per sample (keeps each sample < 2 ms)
const unsigned long DISCHARGE_MS = 2000; // let the capacitors discharge first

// Average a few ADC readings (result in ADC counts, 0-1023)
unsigned int readRaw(int pin) {
  unsigned int sum = 0;
  for (int k = 0; k < ADC_AVG; k++) sum += analogRead(pin);
  return (sum + ADC_AVG / 2) / ADC_AVG;
}

void runStepCapture() {
  // 1. Hold the input at 0 V so every capacitor is fully discharged
  digitalWrite(STEP_PIN, LOW);
  Serial.println(F("# Team Apex: discharging capacitors..."));
  delay(DISCHARGE_MS);

  // 2. Header (sent before timing starts so it can't disturb the sampling)
  Serial.println(F("# Team Apex | zeta = 0.7, wn = 12 rad/s | Fs = 500 Hz"));
  Serial.println(F("Time_us,Input_raw,Output_raw"));
  Serial.flush();

  // 3. Sample every 2 ms; the step is applied exactly at sample PRE_SAMPLES
  unsigned long start  = micros();
  unsigned long stepAt = start + (unsigned long)PRE_SAMPLES * TS_US;
  unsigned long next   = start;
  int late = 0;                       // samples that started too late

  for (int i = 0; i < PRE_SAMPLES + POST_SAMPLES; i++) {
    if ((long)(micros() - next) > 100) late++;   // already >0.1 ms behind schedule
    while ((long)(micros() - next) < 0) { /* wait for the sample time */ }

    if (i == PRE_SAMPLES) digitalWrite(STEP_PIN, HIGH);   // step: t = 0

    long t_us = (long)(micros() - stepAt);   // negative before the step
    unsigned int u = readRaw(ADC_IN_PIN);
    unsigned int y = readRaw(ADC_OUT_PIN);

    Serial.print(t_us);
    Serial.print(',');
    Serial.print(u);
    Serial.print(',');
    Serial.println(y);

    next += TS_US;
  }

  // 4. Return the input to 0 V
  digitalWrite(STEP_PIN, LOW);
  Serial.print(F("# late samples: "));
  Serial.println(late);            // should be 0 (true 500 Hz)
  Serial.println(F("# DONE - send 's' to capture again"));
}

void setup() {
  Serial.begin(250000);        // fast enough to stream 500 samples/s as text
  pinMode(STEP_PIN, OUTPUT);
  digitalWrite(STEP_PIN, LOW);
  delay(500);
  runStepCapture();            // one capture every time the board resets
}

void loop() {
  if (Serial.available() > 0) {
    char cmd = Serial.read();
    if (cmd == 's' || cmd == 'S') runStepCapture();
  }
}
