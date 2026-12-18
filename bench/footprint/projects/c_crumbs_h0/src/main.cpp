#include <Arduino.h>
#include <crumbs_arduino.h>
#include <crumbs_message_helpers.h>
static crumbs_context_t ctx;
static volatile uint8_t sink;
static void on_message(crumbs_context_t *c, const crumbs_message_t *m) { (void)c; sink = m->opcode; }
static void on_request(crumbs_context_t *c, crumbs_message_t *reply) { (void)c; crumbs_msg_init(reply, 0x01, 0x00); }
void setup() { crumbs_arduino_init_peripheral(&ctx, 0x0A); crumbs_set_callbacks(&ctx, on_message, on_request, NULL); }
void loop() {}
