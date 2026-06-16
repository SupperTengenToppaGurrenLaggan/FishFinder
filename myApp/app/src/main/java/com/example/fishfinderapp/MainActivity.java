package com.example.fishfinderapp;

import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.SpannableString;
import android.text.Spanned;
import android.text.style.ForegroundColorSpan;
import android.view.GestureDetector;
import android.view.MotionEvent;
import android.view.View;
import android.widget.ImageView;
import android.widget.TextView;
import android.widget.Toast;

import androidx.appcompat.app.AppCompatActivity;

import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

import retrofit2.Call;
import retrofit2.Callback;
import retrofit2.Response;

public class MainActivity extends AppCompatActivity {
    private static final long ACTUAL_POSTS_AUTO_SWITCH_DELAY_MS = 7000L;
    private static final long POST_FADE_OUT_DURATION_MS = 120L;
    private static final long POST_FADE_IN_DURATION_MS = 180L;

    private TextView appTitleText;
    private TextView actualPostLabel;
    private TextView actualPostTitle;
    private TextView actualPostSummary;
    private TextView actualPostCounter;
    private View actualPostsCard;
    private GestureDetector actualPostsGestureDetector;

    private ImageView gearImage1;
    private ImageView gearImage2;
    private TextView gearTitle1;
    private TextView gearTitle2;
    private View gearCard1;
    private View gearCard2;

    private final List<ActualPostItem> actualPosts = new ArrayList<>();
    private final List<GearItem> gearItems = new ArrayList<>();
    private final ExecutorService imageExecutor = Executors.newFixedThreadPool(2);
    private final Handler mainHandler = new Handler(Looper.getMainLooper());
    private final Runnable actualPostsAutoSwitchRunnable = new Runnable() {
        @Override
        public void run() {
            if (!isActivityVisible || actualPosts.size() <= 1) {
                return;
            }
            showActualPost(actualPostIndex + 1, true, false);
            scheduleActualPostsAutoSwitch();
        }
    };

    private int actualPostIndex = 0;
    private boolean isActivityVisible = false;
    private boolean isPostAnimationRunning = false;
    private Integer pendingAnimatedPostIndex = null;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_main);
        UiInsetsHelper.applyEdgeToEdge(this, R.id.mainRoot);
        AppNavigator.setup(this);
        appTitleText = findViewById(R.id.appTitleText);
        actualPostLabel = findViewById(R.id.actualPostLabel);
        actualPostTitle = findViewById(R.id.actualPostTitle);
        actualPostSummary = findViewById(R.id.actualPostSummary);
        actualPostCounter = findViewById(R.id.actualPostCounter);
        actualPostsCard = findViewById(R.id.actualPostsCard);
        gearCard1 = findViewById(R.id.gearCard1);
        gearCard2 = findViewById(R.id.gearCard2);
        gearImage1 = findViewById(R.id.gearImage1);
        gearImage2 = findViewById(R.id.gearImage2);
        gearTitle1 = findViewById(R.id.gearTitle1);
        gearTitle2 = findViewById(R.id.gearTitle2);

        styleAppTitle();
        setupActualPostsSwipe();

        loadActualPosts();
        loadGearRecommendations();
    }

    @Override
    protected void onResume() {
        super.onResume();
        isActivityVisible = true;
        startActualPostsAutoSwitchIfNeeded();
    }

    @Override
    protected void onPause() {
        super.onPause();
        isActivityVisible = false;
        stopActualPostsAutoSwitch();
    }

    @Override
    protected void onDestroy() {
        stopActualPostsAutoSwitch();
        imageExecutor.shutdownNow();
        super.onDestroy();
    }

    private void styleAppTitle() {
        SpannableString title = new SpannableString("FishFinder");
        title.setSpan(new ForegroundColorSpan(0xFFF2F0FF), 0, 4, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
        title.setSpan(new ForegroundColorSpan(0xFF2F7CFF), 4, title.length(), Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
        appTitleText.setText(title);
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    private void setupActualPostsSwipe() {
        final int swipeThreshold = dp(80);
        final int swipeVelocityThreshold = dp(80);

        actualPostsGestureDetector = new GestureDetector(this, new GestureDetector.SimpleOnGestureListener() {
            @Override
            public boolean onDown(MotionEvent e) {
                return true;
            }

            @Override
            public boolean onFling(MotionEvent e1, MotionEvent e2, float velocityX, float velocityY) {
                if (e1 == null || e2 == null || actualPosts.size() <= 1) {
                    return false;
                }

                float diffX = e2.getX() - e1.getX();
                float diffY = e2.getY() - e1.getY();
                if (Math.abs(diffX) <= Math.abs(diffY)) {
                    return false;
                }
                if (Math.abs(diffX) < swipeThreshold || Math.abs(velocityX) < swipeVelocityThreshold) {
                    return false;
                }

                if (diffX < 0) {
                    onManualActualPostSwitch(actualPostIndex + 1);
                } else {
                    onManualActualPostSwitch(actualPostIndex - 1);
                }
                return true;
            }
        });

        if (actualPostsCard != null) {
            actualPostsCard.setOnTouchListener((v, event) -> {
                boolean handled = actualPostsGestureDetector != null && actualPostsGestureDetector.onTouchEvent(event);
                if (event.getAction() == MotionEvent.ACTION_UP) {
                    v.performClick();
                }
                return handled;
            });
        }
    }

    private void loadActualPosts() {
        showLoadingState();
        RetrofitClient.getApiService().getActualPosts().enqueue(new Callback<ActualPostsResponse>() {
            @Override
            public void onResponse(Call<ActualPostsResponse> call, Response<ActualPostsResponse> response) {
                actualPosts.clear();
                if (response.isSuccessful() && response.body() != null && response.body().isFound()) {
                    List<ActualPostItem> posts = response.body().getPosts();
                    if (posts != null) {
                        actualPosts.addAll(posts);
                    }
                }

                if (actualPosts.isEmpty()) {
                    showEmptyState();
                } else {
                    actualPostIndex = 0;
                    showActualPost(actualPostIndex, false, false);
                    startActualPostsAutoSwitchIfNeeded();
                }
            }

            @Override
            public void onFailure(Call<ActualPostsResponse> call, Throwable t) {
                actualPosts.clear();
                showEmptyState();
            }
        });
    }

    private void loadGearRecommendations() {
        RetrofitClient.getApiService().getGearRecommendations().enqueue(new Callback<GearRecommendationsResponse>() {
            @Override
            public void onResponse(Call<GearRecommendationsResponse> call, Response<GearRecommendationsResponse> response) {
                gearItems.clear();
                if (response.isSuccessful() && response.body() != null && response.body().getItems() != null) {
                    gearItems.addAll(response.body().getItems());
                }
                showGear();
            }

            @Override
            public void onFailure(Call<GearRecommendationsResponse> call, Throwable t) {
                showGear();
            }
        });
    }

    private void onManualActualPostSwitch(int targetIndex) {
        if (actualPosts.isEmpty()) {
            return;
        }
        showActualPost(targetIndex, true, true);
    }

    private void showLoadingState() {
        stopActualPostsAutoSwitch();
        actualPostLabel.setText("Обновляем подборку постов");
        actualPostTitle.setText("Загружаем свежие рыболовные посты");
        actualPostSummary.setText("Сейчас подберём до четырёх разных публикаций из базы FishFinder.");
        actualPostCounter.setText("...");
    }

    private void showEmptyState() {
        stopActualPostsAutoSwitch();
        cancelPostTextAnimations();
        actualPostLabel.setText("Новые посты появятся автоматически");
        actualPostTitle.setText("Пока нет свежих постов для показа");
        actualPostSummary.setText("Когда бот получит новые публикации, на главном экране автоматически появится подборка до четырёх разных постов.");
        actualPostCounter.setText("0 / 0");
    }

    private void showActualPost(int index, boolean animate, boolean resetTimer) {
        if (actualPosts.isEmpty()) {
            showEmptyState();
            return;
        }

        int targetIndex = normalizePostIndex(index);
        if (animate) {
            animateToActualPost(targetIndex);
        } else {
            bindActualPost(targetIndex);
        }

        if (resetTimer) {
            restartActualPostsAutoSwitchTimer();
        }
    }

    private int normalizePostIndex(int index) {
        int size = actualPosts.size();
        if (size == 0) {
            return 0;
        }
        if (index < 0) {
            return size - 1;
        }
        if (index >= size) {
            return 0;
        }
        return index;
    }

    private void animateToActualPost(int targetIndex) {
        if (isPostAnimationRunning) {
            pendingAnimatedPostIndex = targetIndex;
            return;
        }

        isPostAnimationRunning = true;
        pendingAnimatedPostIndex = null;
        cancelPostTextAnimations();

        actualPostLabel.animate().alpha(0f).setDuration(POST_FADE_OUT_DURATION_MS).start();
        actualPostTitle.animate().alpha(0f).setDuration(POST_FADE_OUT_DURATION_MS).start();
        actualPostSummary.animate().alpha(0f).setDuration(POST_FADE_OUT_DURATION_MS).withEndAction(() -> {
            bindActualPost(targetIndex);

            actualPostLabel.setAlpha(0f);
            actualPostTitle.setAlpha(0f);
            actualPostSummary.setAlpha(0f);

            actualPostLabel.animate().alpha(1f).setDuration(POST_FADE_IN_DURATION_MS).start();
            actualPostTitle.animate().alpha(1f).setDuration(POST_FADE_IN_DURATION_MS).start();
            actualPostSummary.animate().alpha(1f).setDuration(POST_FADE_IN_DURATION_MS).withEndAction(this::onPostAnimationCompleted).start();
        }).start();
    }

    private void onPostAnimationCompleted() {
        isPostAnimationRunning = false;
        if (pendingAnimatedPostIndex != null) {
            int nextIndex = pendingAnimatedPostIndex;
            pendingAnimatedPostIndex = null;
            if (!actualPosts.isEmpty() && nextIndex != actualPostIndex) {
                animateToActualPost(normalizePostIndex(nextIndex));
            }
        }
    }

    private void cancelPostTextAnimations() {
        actualPostLabel.animate().cancel();
        actualPostTitle.animate().cancel();
        actualPostSummary.animate().cancel();
    }

    private void bindActualPost(int index) {
        if (actualPosts.isEmpty()) {
            showEmptyState();
            return;
        }

        actualPostIndex = normalizePostIndex(index);
        ActualPostItem post = actualPosts.get(actualPostIndex);

        actualPostLabel.setText(fixText(buildPostLabel(post)));
        actualPostTitle.setText(fixText(nonEmpty(post.getTitle(), "Актуальный рыболовный пост")));
        actualPostSummary.setText(fixText(nonEmpty(post.getSummary(), "Публикация из базы FishFinder без краткого описания.")));
        actualPostCounter.setText((actualPostIndex + 1) + " / " + actualPosts.size());
    }

    private void startActualPostsAutoSwitchIfNeeded() {
        stopActualPostsAutoSwitch();
        if (isActivityVisible && actualPosts.size() > 1) {
            scheduleActualPostsAutoSwitch();
        }
    }

    private void restartActualPostsAutoSwitchTimer() {
        startActualPostsAutoSwitchIfNeeded();
    }

    private void scheduleActualPostsAutoSwitch() {
        mainHandler.removeCallbacks(actualPostsAutoSwitchRunnable);
        mainHandler.postDelayed(actualPostsAutoSwitchRunnable, ACTUAL_POSTS_AUTO_SWITCH_DELAY_MS);
    }

    private void stopActualPostsAutoSwitch() {
        mainHandler.removeCallbacks(actualPostsAutoSwitchRunnable);
    }

    private void showGear() {
        bindGear(0, gearCard1, gearImage1, gearTitle1, "Витрина рекомендаций в разработке");
        bindGear(1, gearCard2, gearImage2, gearTitle2, "Подбор снастей будет добавлен");
    }

    private void bindGear(int index, View card, ImageView image, TextView title, String fallbackTitle) {
        image.setScaleType(ImageView.ScaleType.CENTER_INSIDE);
        image.setPadding(dp(34), dp(34), dp(34), dp(34));
        image.setImageResource(R.drawable.fishfinder_logo);

        if (index >= gearItems.size()) {
            title.setText(fallbackTitle);
            card.setOnClickListener(null);
            card.setClickable(false);
            return;
        }

        GearItem item = gearItems.get(index);
        title.setText(nonEmpty(item.getTitle(), "Рекомендация из поста"));
        loadImageIfPossible(item.getImage_url(), image);
        card.setClickable(true);
        ClickGuard.setDebouncedClickListener(card, () -> openLink(item.getLink()));
    }

    private void openLink(String link) {
        if (link == null || link.trim().isEmpty()) {
            Toast.makeText(this, "Ссылка для рекомендации недоступна", Toast.LENGTH_SHORT).show();
            return;
        }
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(link.trim())));
        } catch (Exception e) {
            Toast.makeText(this, "Не удалось открыть ссылку", Toast.LENGTH_SHORT).show();
        }
    }

    private void loadImageIfPossible(String imageUrl, ImageView imageView) {
        if (imageUrl == null || imageUrl.trim().isEmpty()) {
            return;
        }

        imageExecutor.execute(() -> {
            try {
                URL url = new URL(imageUrl.trim());
                HttpURLConnection connection = (HttpURLConnection) url.openConnection();
                connection.setConnectTimeout(5000);
                connection.setReadTimeout(5000);
                connection.connect();
                try (InputStream inputStream = connection.getInputStream()) {
                    Bitmap bitmap = BitmapFactory.decodeStream(inputStream);
                    if (bitmap != null) {
                        runOnUiThread(() -> {
                            imageView.setPadding(0, 0, 0, 0);
                            imageView.setScaleType(ImageView.ScaleType.CENTER_CROP);
                            imageView.setImageBitmap(bitmap);
                        });
                    }
                }
            } catch (Exception ignored) {
            }
        });
    }

    private String buildPostLabel(ActualPostItem post) {
        String region = fixText(nonEmpty(post.getRegion(), "Регион не указан"));
        String fish = fixText(nonEmpty(post.getFish(), "рыба не указана"));
        String date = fixText(nonEmpty(post.getPublished_date(), "дата не указана"));
        return region + " • " + fish + " • " + date;
    }

    private String fixText(String value) {
        return TextFixer.fix(value);
    }

    private String nonEmpty(String value, String fallback) {
        return value == null || value.trim().isEmpty() ? fallback : value.trim();
    }
}



