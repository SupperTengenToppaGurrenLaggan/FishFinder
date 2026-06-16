package com.example.fishfinderapp;

import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.net.Uri;
import android.os.Bundle;
import android.view.View;
import android.widget.TextView;
import android.widget.Toast;

import androidx.annotation.Nullable;
import androidx.appcompat.app.AppCompatActivity;

import com.google.android.material.imageview.ShapeableImageView;

import java.io.InputStream;

public class ProfileActivity extends AppCompatActivity {
    private static final int PICK_AVATAR_REQUEST = 715;
    private LocalDatabaseHelper databaseHelper;
    private UserProfile userProfile;
    private ShapeableImageView avatarView;
    private TextView phoneValue;
    private String avatarUri;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_profile);
        UiInsetsHelper.applyEdgeToEdge(this, R.id.profileRoot);
        AppNavigator.setup(this);
        databaseHelper = new LocalDatabaseHelper(this);
        avatarView = findViewById(R.id.profileAvatar);
        phoneValue = findViewById(R.id.profilePhoneValue);

        View changeAvatarButton = findViewById(R.id.changeAvatarButton);
        View editProfileButton = findViewById(R.id.editProfileButton);
        View openSettingsButton = findViewById(R.id.openSettingsButton);

        ClickGuard.setDebouncedClickListener(changeAvatarButton, this::pickAvatar);
        ClickGuard.setDebouncedClickListener(editProfileButton, () -> startActivity(new Intent(this, EditProfileActivity.class)));
        ClickGuard.setDebouncedClickListener(openSettingsButton, () -> startActivity(new Intent(this, SettingsActivity.class)));

        fillProfile();
    }

    @Override
    protected void onResume() {
        super.onResume();
        fillProfile();
    }

    private void fillProfile() {
        userProfile = databaseHelper.getUser();
        avatarView.setImageResource(R.drawable.avatar);
        if (userProfile == null) {
            phoneValue.setText("Телефон: не указан");
            avatarUri = null;
            return;
        }
        avatarUri = userProfile.getAvatarUri();
        phoneValue.setText("Телефон: " + safe(userProfile.getPhone()));
        applyAvatar();
    }

    private void pickAvatar() {
        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType("image/*");
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
        startActivityForResult(intent, PICK_AVATAR_REQUEST);
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, @Nullable Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == PICK_AVATAR_REQUEST && resultCode == RESULT_OK && data != null && data.getData() != null) {
            Uri uri = data.getData();
            try {
                getContentResolver().takePersistableUriPermission(uri, Intent.FLAG_GRANT_READ_URI_PERMISSION);
            } catch (Exception ignored) {
                // The URI can still be used for this session.
            }
            avatarUri = uri.toString();
            if (userProfile != null) {
                databaseHelper.updateProfile(
                        emptyIfNull(userProfile.getName()),
                        emptyIfNull(userProfile.getCity()),
                        emptyIfNull(userProfile.getFavoriteFish()),
                        avatarUri
                );
                Toast.makeText(this, "Фото профиля обновлено", Toast.LENGTH_SHORT).show();
            }
            applyAvatar();
        }
    }

    private void applyAvatar() {
        avatarView.setImageResource(R.drawable.avatar);
        if (avatarUri == null || avatarUri.trim().isEmpty()) {
            return;
        }

        try {
            Uri parsed = Uri.parse(avatarUri);
            try (InputStream stream = getContentResolver().openInputStream(parsed)) {
                Bitmap bitmap = stream == null ? null : BitmapFactory.decodeStream(stream);
                if (bitmap != null) {
                    avatarView.setImageBitmap(bitmap);
                }
            }
        } catch (Exception e) {
            avatarView.setImageResource(R.drawable.avatar);
        }
    }

    private String safe(String value) {
        return value == null || value.trim().isEmpty() ? "Не указано" : value;
    }

    private String emptyIfNull(String value) {
        return value == null ? "" : value;
    }
}
