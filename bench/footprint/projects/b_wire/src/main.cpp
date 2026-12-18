#include <Arduino.h>
#include <Wire.h>
static void on_recv(int n) { while (Wire.available()) { (void)Wire.read(); } (void)n; }
static void on_req(void) { Wire.write((uint8_t)0); }
void setup() { Wire.begin((uint8_t)0x0A); Wire.onReceive(on_recv); Wire.onRequest(on_req); }
void loop() {}
