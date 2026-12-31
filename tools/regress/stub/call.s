@ The `call` command's stub (tools/headless/gbarun.c): calls one game function from inside the main loop.
@ gbarun writes this to 0x0203F800, EWRAM the game doesn't use, and points gMain.callback1 at it for one step.
@ The block at 0x0203F880: function, 6 arguments, result, done, old callback1, &gMain.callback1.
	.syntax unified
	.cpu arm7tdmi
	.thumb
	.text
	.equ FUNC, 0x00
	.equ ARGS, 0x04
	.equ RESULT, 0x1C
	.equ DONE, 0x20
	.equ OLD_CALLBACK, 0x24
	.equ CALLBACK, 0x28

	push	{r4, r5, r6, lr}
	sub	sp, #8
	ldr	r4, =0x0203F880
	movs	r0, #1			@ started
	str	r0, [r4, #DONE]
	ldr	r5, [r4, #CALLBACK]	@ callback1 is what it was before, unless the function sets another
	ldr	r0, [r4, #OLD_CALLBACK]
	str	r0, [r5]
	ldr	r0, [r4, #ARGS + 16]
	str	r0, [sp]
	ldr	r0, [r4, #ARGS + 20]
	str	r0, [sp, #4]
	ldr	r6, [r4, #FUNC]
	ldr	r0, [r4, #ARGS]
	ldr	r1, [r4, #ARGS + 4]
	ldr	r2, [r4, #ARGS + 8]
	ldr	r3, [r4, #ARGS + 12]
	bl	call_r6
	str	r0, [r4, #RESULT]
	movs	r0, #2			@ finished
	str	r0, [r4, #DONE]
	add	sp, #8
	pop	{r4, r5, r6}
	pop	{r1}
	bx	r1
call_r6:
	bx	r6
	.pool
