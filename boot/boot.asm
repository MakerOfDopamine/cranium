; Cranium's boot sector: a brainfuck interpreter. This is all of Cranium's x86 (see DESIGN.md).
;
; The BIOS loads these 512 bytes at 0x7C00 and jumps here. We load the brainfuck program (the
; 64 KiB that follow us on the disk) to 0x7E00, switch interrupts off, and interpret it.
;
; Build: tools/build.py (it passes PROGRAM, the file holding the brainfuck program).
; Byte N of the disk image ends up at physical address 0x7C00 + N.
;
; Register roles (tools/build.py writes them to build/disk.bf.json for the viewer):
;   DS:SI  the brainfuck instruction pointer. DS stays 0x07E0, so SI is the offset into the program.
;   ES:DI  the head. ES is always a multiple of 0x1000, so ES changes exactly when the head
;          crosses a 64 KiB boundary. The head starts at 0x17E00, just past the loaded 64 KiB.
;   CX     only inside a bracket scan: how many brackets are still open.
; At the label bf_fetch, DS:SI points at the next brainfuck instruction to run.
;
; Speed matters more than size here: every brainfuck instruction pays for the compares before
; its own, so the compares are in order of how often each instruction runs, and the two bracket
; scans are as short as they can be per byte. tools/sim counts instructions by this code;
; tests/test_calibrate.py checks its numbers against QEMU. If you change this file, update
; the table in tools/sim/sim.c.
;
; Known limits (as designed): '.' and ',' read the port number as the word at head+1, which is
; wrong if that word crosses a 64 KiB boundary (tools/kit refuses to place a port there). The
; head wraps from 0xFFFFF to 0 and back.

bits 16
org 0x7C00

PROG_SEG  equ 0x07E0                ; the program goes to physical 0x7E00, right after us
HEAD_SEG  equ 0x1000                ; the head starts at 1000:7E00 = physical 0x17E00
HEAD_OFF  equ 0x7E00

boot:
    jmp 0x0000:main                 ; make sure CS = 0 (some BIOSes jump to 07C0:0000)

main:
    xor ax, ax
    mov ds, ax
    mov ss, ax
    mov sp, 0x7C00                  ; a small stack below us, for the BIOS call

    ; Load the 64 KiB after this sector in one BIOS disk read (int 13h, AH = 42h).
    mov si, dap
    mov ah, 0x42                    ; DL still holds the boot drive number from the BIOS
    int 0x13
    jc halt

    cli                             ; from here on, nothing interrupts the interpreter
    cld                             ; lodsb moves SI forwards

    mov ax, PROG_SEG
    mov ds, ax
    xor si, si                      ; the instruction pointer starts at the program's first byte
    mov ax, HEAD_SEG
    mov es, ax
    mov di, HEAD_OFF

bf_fetch:
    lodsb                           ; AL = the instruction at DS:SI, and SI moves past it
    cmp al, '>'
    je op_right
    cmp al, '<'
    je op_left
    cmp al, '+'
    je op_inc
    cmp al, '-'
    je op_dec
    cmp al, '['
    je op_open
    cmp al, ']'
    je op_close
    cmp al, '.'
    je op_out
    cmp al, ','
    je op_in
    test al, al
    jnz bf_fetch                    ; anything else is a comment, except 0x00:

halt:                               ; 0x00 under the instruction pointer stops the machine
    cli
    hlt
    jmp halt

op_right:
    inc di
    jnz bf_fetch
    mov ax, es                      ; DI wrapped past 0xFFFF: move ES on by 64 KiB
    add ax, 0x1000
    mov es, ax
    jmp bf_fetch

op_left:
    sub di, 1
    jnc bf_fetch
    mov ax, es                      ; DI wrapped below 0: move ES back by 64 KiB
    sub ax, 0x1000
    mov es, ax
    jmp bf_fetch

op_inc:
    inc byte [es:di]
    jmp bf_fetch

op_dec:
    dec byte [es:di]
    jmp bf_fetch

op_out:                             ; port number = the two cells right of the head, low byte first
    mov dx, [es:di+1]
    mov al, [es:di]
    out dx, al
    jmp bf_fetch

op_in:
    mov dx, [es:di+1]
    in al, dx
    mov [es:di], al
    jmp bf_fetch

op_open:                            ; '[': if the cell is 0, skip to just past the matching ']'
    cmp byte [es:di], 0
    jne bf_fetch
    mov cx, 1
.scan:
    lodsb
    cmp al, '['
    jb .low                         ; most bytes: the six other instructions sort below '['
    je .deeper
    cmp al, ']'
    jne .scan
    loop .scan                      ; one bracket closed; carry on unless it was ours
    jmp bf_fetch
.low:
    test al, al
    jnz .scan
    jmp halt                        ; no matching ']' before a 0x00: stop
.deeper:
    inc cx
    jmp .scan

op_close:                           ; ']': if the cell is not 0, go back to just past the matching '['
    cmp byte [es:di], 0
    je bf_fetch
    sub si, 2                       ; SI was past the ']'; start at the byte before it
    mov cx, 1
    std                             ; lodsb now moves SI backwards
.scan:
    lodsb
    cmp al, '['
    jb .low
    je .shallower
    cmp al, ']'
    jne .scan
    inc cx
    jmp .scan
.low:
    test al, al
    jnz .scan
    jmp halt                        ; no matching '[' before a 0x00: stop
.shallower:
    loop .scan                      ; one bracket opened; carry on unless it was ours
    cld
    add si, 2                       ; SI went one below the '['; continue just past it
    jmp bf_fetch

dap:                                ; "disk address packet" for int 13h AH = 42h
    db 0x10, 0                      ; its size, reserved
    dw 128                          ; sectors to read (128 x 512 = 64 KiB)
    dw 0x0000, PROG_SEG             ; where to put them: 07E0:0000 = physical 0x7E00
    dq 1                            ; first sector to read (sector 0 is this boot sector)

times 510-($-$$) db 0
dw 0xAA55

; The brainfuck program, then zero padding up to 64 KiB.
prog:
incbin PROGRAM
times 0x10000-($-prog) db 0
