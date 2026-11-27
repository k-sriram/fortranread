program source_sequences
  use, intrinsic :: iso_fortran_env, only: iostat_end
  implicit none
  integer :: unit, stat, first, second
  character(len=1024) :: path
  character(len=4) :: internal_number, internal_bad
  character(len=8) :: field
  call get_command_argument(1, path)
  open(newunit=unit, file=trim(path), status='old', action='read', &
       form='formatted', access='sequential')
  backspace(unit)
  call record('first')
  call record('blank')
  backspace(unit)
  call record('blank_again')
  call record('last')
  call record('endfile')
  backspace(unit)
  call record('endfile_again')
  backspace(unit)
  backspace(unit)
  call record('last_again')
  rewind(unit)
  call record('rewound')
  call record('blank_after_rewind')
  call record('last_after_rewind')
  call record('endfile_after_rewind')
  ! Deliberately prohibited input: record only the processor's error diagnosis.
  call record('past_endfile')
  rewind(unit)
  call record('recovered')
  close(unit)
  internal_number = '17  '
  read(internal_number, *, iostat=stat) first, second
  call condition('internal_eof', stat)
  read(internal_number, '(A)', iostat=stat) field
  if (stat == 0) then
    call observation('internal_after_eof', stat, field)
  else
    call condition('internal_after_eof', stat)
  end if
  internal_bad = 'oops'
  read(internal_bad, *, iostat=stat) first
  call condition('internal_error', stat)
  read(internal_bad, '(A)', iostat=stat) field
  if (stat == 0) then
    call observation('internal_after_error', stat, field)
  else
    call condition('internal_after_error', stat)
  end if
contains
  subroutine record(label)
    character(len=*), intent(in) :: label
    integer :: status
    character(len=8) :: value
    read(unit, '(A)', iostat=status) value
    if (status == 0) then
      call observation(label, status, value)
    else
      call condition(label, status)
    end if
  end subroutine record
  subroutine condition(label, status)
    character(len=*), intent(in) :: label
    integer, intent(in) :: status
    character(len=5) :: name
    if (status == 0) then
      name = 'OK'
    else if (status == iostat_end) then
      name = 'EOF'
    else
      name = 'ERROR'
    end if
    write(*, '(A)') label // ' ' // trim(name)
  end subroutine condition
  subroutine observation(label, status, value)
    character(len=*), intent(in) :: label
    integer, intent(in) :: status
    character(len=8), intent(in) :: value
    character(len=16) :: hex
    integer :: i
    if (status /= 0) then
      ! Undefined destinations are never evaluated to print a value.
      call condition(label, status)
      return
    end if
    do i = 1, len(value)
      write(hex(2*i-1:2*i), '(Z2.2)') iachar(value(i:i))
    end do
    write(*, '(A)') label // ' OK ' // hex
  end subroutine observation
end program source_sequences
