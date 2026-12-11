# Stage 16 sub-stage dispatch (each sub-stage starts from the previous export; Stage 15 itself is never rebuilt here).
STAGE_FILES={'uppertank':['uppertank.py'],'stage16':[]}
for filename in STAGE_FILES[stage]:
    exec(compile((D/'source'/filename).read_text(),filename,'exec'),globals())
