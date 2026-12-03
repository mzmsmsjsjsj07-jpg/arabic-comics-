package com.paddle.ocr.engine

import ai.onnxruntime.OrtException
import ai.onnxruntime.OrtSession
import android.util.Log
import java.util.concurrent.ScheduledThreadPoolExecutor
import java.util.concurrent.TimeUnit
import java.util.concurrent.TimeoutException

class OcrInferenceTimeout(stage: String) : TimeoutException("Paddle OCR timed out during " + stage)

internal object OcrInferenceDeadline {
    private val scheduler = ScheduledThreadPoolExecutor(1) { action ->
        Thread(action, "cr-ocr-deadline").apply { isDaemon = true }
    }.apply { removeOnCancelPolicy = true }

    fun run(
        stage: String,
        timeoutMs: Long,
        infer: (OrtSession.RunOptions) -> OrtSession.Result
    ): OrtSession.Result {
        if (timeoutMs <= 0) throw OcrInferenceTimeout(stage)
        return OrtSession.RunOptions().use { options ->
            val lock = Any()
            var finished = false
            var timedOut = false
            val timer = scheduler.schedule(Runnable {
                synchronized(lock) {
                    if (!finished) {
                        timedOut = true
                        try {
                            options.setTerminate(true)
                        } catch (error: OrtException) {
                            Log.w("CR-OCR", "Unable to signal termination during " + stage, error)
                        }
                    }
                }
            }, timeoutMs, TimeUnit.MILLISECONDS)
            val result = try {
                try {
                    infer(options)
                } finally {
                    synchronized(lock) { finished = true }
                    timer.cancel(false)
                }
            } catch (error: OrtException) {
                if (timedOut) throw OcrInferenceTimeout(stage).apply { initCause(error) }
                throw error
            }
            if (timedOut) {
                result.close()
                throw OcrInferenceTimeout(stage)
            }
            result
        }
    }
}
