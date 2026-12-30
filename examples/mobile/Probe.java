package org.example.tachyonprobe;

import android.app.Activity;
import android.os.Bundle;
import android.widget.TextView;
import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.util.concurrent.TimeUnit;

public final class Probe extends Activity {
    // The installer extracts the two signed ARM64 programs into this app's
    // native directory. Never execute code supplied through an intent.
    private int probe(String name) throws IOException, InterruptedException {
        File path = new File(getApplicationInfo().nativeLibraryDir, "lib" + name + ".so");
        if (!path.isFile() || !path.canExecute()) {
            throw new IOException("The system did not install " + path.getName() + " as executable.");
        }
        Process child = new ProcessBuilder(path.getAbsolutePath()).redirectErrorStream(true).start();
        try (InputStream output = child.getInputStream()) {
            child.getOutputStream().close();
            if (!child.waitFor(10, TimeUnit.SECONDS)) {
                throw new IOException("The " + name + " test timed out.");
            }
            // Each probe emits either no text or one fixed short error.
            byte[] text = new byte[512];
            int length = 0;
            while (length < text.length) {
                int count = output.read(text, length, text.length - length);
                if (count < 0) break;
                length += count;
            }
            String message = new String(text, 0, length, java.nio.charset.StandardCharsets.UTF_8);
            if (name.equals("fail") ? !message.startsWith("The result is out of range.") : length != 0) {
                throw new IOException("Unexpected " + name + " output. " + message);
            }
            return child.exitValue();
        } finally {
            if (child.isAlive()) child.destroyForcibly();
        }
    }

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        TextView result = new TextView(this);
        result.setPadding(48, 64, 48, 48);
        result.setTextSize(20);
        result.setText("Running native checks");
        setContentView(result);
        new Thread(() -> {
            String summary;
            try {
                int first = probe("pass");
                int error = probe("fail");
                int retry = probe("pass");
                String verdict = first == 0 && error == 1 && retry == 0 ? "Passed" : "Failed";
                summary = verdict + "\n\nFactorial   " + first + "\nOverflow   " + error +
                          "\nRetry   " + retry + "\n\nExpected exit codes 0, 1, 0";
            } catch (Exception ex) {
                summary = "Failed\n" + ex.toString();
            }
            final String label = summary;
            runOnUiThread(() -> { if (!isDestroyed()) result.setText(label); });
        }, "tachyon-probe").start();
    }
}
