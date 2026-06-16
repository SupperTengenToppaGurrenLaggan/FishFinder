package com.example.fishfinderapp;

import android.content.Intent;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.widget.TextView;

import androidx.appcompat.app.AppCompatActivity;

public class SplashActivity extends AppCompatActivity {
    private static final int SPLASH_DELAY = 2200;
    private TextView tipText;
    private final Handler handler = new Handler(Looper.getMainLooper());

    private final String[] tips = {
            "Подбираем свежие рыболовные посты...",
            "Фильтруем отчёты по региону и рыбе...",
            "Готовим удобный поиск для вашего улова..."
    };
    private int currentIndex = 0;

    private final Runnable textSwitcher = new Runnable() {
        @Override
        public void run() {
            if (tipText != null) {
                currentIndex = (currentIndex + 1) % tips.length;
                tipText.setText(tips[currentIndex]);
                handler.postDelayed(this, 900);
            }
        }
    };

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_splash);
        UiInsetsHelper.applyEdgeToEdge(this, R.id.splashRoot);
        tipText = findViewById(R.id.tipText);
        tipText.setText(tips[0]);
        handler.postDelayed(textSwitcher, 900);
        handler.postDelayed(() -> {
            LocalDatabaseHelper db = new LocalDatabaseHelper(this);
            Class<?> next = db.hasUser() ? MainActivity.class : RegisterActivity.class;
            startActivity(new Intent(SplashActivity.this, next));
            finish();
        }, SPLASH_DELAY);
    }

    @Override
    protected void onDestroy() {
        handler.removeCallbacksAndMessages(null);
        super.onDestroy();
    }
}
