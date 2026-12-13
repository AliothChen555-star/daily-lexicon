package org.dailylexicon.app;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertTrue;

import android.content.Context;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;
import java.io.IOException;
import java.io.InputStream;
import org.junit.Test;
import org.junit.runner.RunWith;

@RunWith(AndroidJUnit4.class)
public class OfflineAssetsTest {
    @Test
    public void applicationIncludesOfflineVocabularyAndLicenses() throws IOException {
        Context app = InstrumentationRegistry.getInstrumentation().getTargetContext();
        assertEquals("org.dailylexicon.app", app.getPackageName());
        for (String name : new String[] {
            "index.html", "lexicon.sqlite", "audio/manifest.json",
            "audio/see.wav", "audio/abandon.ogg", "audio/abandon--1.ogg",
            "licenses/ECDICT-LICENSE", "licenses/CONTENT-LICENSE.md"
        }) {
            try (InputStream input = app.getAssets().open("public/" + name)) {
                assertTrue(name, input.read() >= 0);
            }
        }
    }
}
