# Quiz cases

326 X-rays in `cases.csv`. The answers and outlines come from the datasets' expert labels, not from our AI.

| Set | Cases | Source | Licence |
|---|---|---|---|
| Bones | 242 (121 fractured, 121 normal) | FracAtlas, Abedeen et al., Scientific Data 10, 521 (2023), https://doi.org/10.1038/s41597-023-02432-4 | CC BY 4.0: free to share with credit. Data: https://doi.org/10.6084/m9.figshare.22363012 |
| Dental | 84 (21 each: impacted tooth, caries, deep caries, periapical lesion) | DENTEX, Hamamci et al., arXiv:2305.19112 (2023), https://huggingface.co/datasets/ibrahimhamamci/DENTEX | CC BY-NC-SA 4.0: non-commercial, credit the authors, share alike |

Images were converted to grayscale and resized to at most 1000 pixels. Dental images are cropped around the tooth in question.

## How difficulty is graded

Every X-ray is ranked against others of the same kind (same body part, or same dental problem), then split into easy, medium and hard. Bone cases leave a gap between the levels so they are clearly different.

- **Fractures:** size of the doctors' outline (50%), how clearly the break stands out from the bone around it (25%), sharpness of the image (15%), one break or several (10%).
- **Normal bones:** how suspicious the X-ray looks to our outline model (65%), sharpness (35%). A normal X-ray that looks like a fracture is a hard one.
- **Dental:** contrast inside the tooth (40%), sharpness (30%), size of the tooth on the image (30%).

Bone X-rays with casts, metalwork or two films side by side were left out because they give the answer away.

## Check

For fractures the outline model was not used in the grading. It marks an area on 85% of the easy fractures, 54% of the medium and 37% of the hard ones. Some of these images were in its training data, so read this as a check of the order of the levels, not as the model's accuracy.

The grading is calculated from the image. A doctor has not reviewed it yet. `?admin=1` shows how often students get each level right.

Every quiz question allows 30 seconds, for every specialty, body part and image-difficulty level. On timeout the question is recorded as unanswered and the review remains available.
