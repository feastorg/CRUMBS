# simple_peripheral (PlatformIO)

A peripheral that dumps every frame it receives and answers reads with one
fixed frame. Pair with `simple_controller`.

- Address `0x10`. Reply: for the requested opcode `0x00` (GET_VERSION, the
  default) the 5-byte version reply, module version 1.0.0; for any other,
  `type 0x10, opcode 0x42, data DE AD BE EF`.
- Serial 115200: `CRUMBS PlatformIO peripheral (Nano) - init at address 0x10`,
  then per frame `Received message: type_id=<t> cmd=<op> data_len=<n>` and a
  second line with ` data[i]=0x..` for every byte.
- Envs `nanoatmega328new` (default), `nanoatmega328old`, `esp32dev`; the
  project pins the published library.

```sh
pio run -e nanoatmega328new -t upload && pio device monitor
```
